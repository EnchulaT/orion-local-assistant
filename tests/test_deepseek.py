"""J08, J10–J13: DeepSeek opcional con transporte simulado. Ninguna prueba toca la red ni el llavero real."""
import json
import socket
from datetime import date

import pytest

from core import deepseek as ds
from core import llavero
from core.config import DEFAULT_CONFIG

CLAVE = "sk-prueba-0123456789abcdefABCDEF"


class Transporte:
    def __init__(self, estado=200, cuerpo=None, error=None):
        self.estado, self.error, self.llamadas = estado, error, []
        self.cuerpo = cuerpo if cuerpo is not None else json.dumps({
            "choices": [{"message": {"content": "Respuesta de prueba."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 11, "total_tokens": 18}}).encode()

    def __call__(self, url, cabeceras, datos, timeout):
        self.llamadas.append((url, dict(cabeceras), datos, timeout))
        if self.error:
            raise self.error
        return self.estado, self.cuerpo


def servicio(tmp_path, transporte=None, activo=True, hoy=lambda: date(2026, 12, 17), **cfg):
    c = dict(DEFAULT_CONFIG, deepseek_activo=activo, deepseek_uso=str(tmp_path / "uso.json"), **cfg)
    return ds.crear(c, transporte=transporte or Transporte(), obtener_clave=lambda: CLAVE, hoy=hoy)


def enviar_todo(srv, pregunta, modo="completo"):
    a = srv.propuesta(pregunta).aprobar(modo)
    return srv.enviar(a, a.datos)


# ------------------------------------------------------------------ J08: adaptador

def test_j08_envio_correcto_usa_la_url_oficial_el_bearer_y_un_cuerpo_minimo(tmp_path):
    t = Transporte()
    r = enviar_todo(servicio(tmp_path, t), "¿Cuánto es 2 más 2?")
    assert r == {"texto": "Respuesta de prueba.", "tokens_entrada": 7, "tokens_salida": 11, "tokens": 18}
    url, cab, datos, timeout = t.llamadas[0]
    assert url == "https://api.deepseek.com/chat/completions" and cab["Authorization"] == f"Bearer {CLAVE}" and timeout == 20
    cuerpo = json.loads(datos)
    assert [m["role"] for m in cuerpo["messages"]] == ["user"] and cuerpo["messages"][0]["content"] == "¿Cuánto es 2 más 2?"
    assert not {"tools", "tool_choice", "functions"} & set(cuerpo) and cuerpo["stream"] is False


@pytest.mark.parametrize("estado", [400, 401, 402, 429, 500, 503])
def test_j08_errores_http_se_traducen_sin_filtrar_la_clave(tmp_path, estado):
    srv = servicio(tmp_path, Transporte(estado=estado, cuerpo=f"error con {CLAVE}".encode()))
    with pytest.raises(ds.ErrorHTTP) as e:
        enviar_todo(srv, "hola")
    assert e.value.estado == estado and CLAVE not in str(e.value)


def test_j08_tiempo_de_espera_y_caida_de_red(tmp_path):
    with pytest.raises(ds.TiempoAgotado):
        enviar_todo(servicio(tmp_path, Transporte(error=socket.timeout("lento"))), "hola")
    with pytest.raises(ds.ErrorRemoto) as e:
        enviar_todo(servicio(tmp_path, Transporte(error=ConnectionResetError(CLAVE))), "hola")
    assert CLAVE not in str(e.value)


@pytest.mark.parametrize("cuerpo", [b"no es json", b"{}", b'{"choices": []}', json.dumps(
    {"choices": [{"message": {"content": "  "}}]}).encode()])
def test_j08_respuesta_malformada_o_vacia(tmp_path, cuerpo):
    with pytest.raises(ds.RespuestaInvalida):
        enviar_todo(servicio(tmp_path, Transporte(cuerpo=cuerpo)), "hola")


def test_j08_sin_clave_en_el_llavero_no_envia_nada(tmp_path):
    t = Transporte()
    c = dict(DEFAULT_CONFIG, deepseek_activo=True, deepseek_uso=str(tmp_path / "u.json"))

    def sin_clave():
        raise llavero.ClaveAusente("no hay clave guardada para deepseek")
    srv = ds.crear(c, transporte=t, obtener_clave=sin_clave)
    with pytest.raises(ds.ErrorRemoto) as e:
        enviar_todo(srv, "hola")
    assert t.llamadas == [] and "ClaveAusente" in str(e.value)


def test_j08_apagado_por_defecto_en_la_configuracion():
    assert DEFAULT_CONFIG["deepseek_activo"] is False
    assert llavero.sin_claves_en_config(DEFAULT_CONFIG) == []          # la clave es una referencia, no un valor


def test_j08_desactivado_no_llama_al_transporte_aunque_se_fuerce(tmp_path):
    t = Transporte()
    with pytest.raises(ds.ErrorRemoto):
        enviar_todo(servicio(tmp_path, t, activo=False), "hola")
    assert t.llamadas == []


# ------------------------------------------------------------------ J10: activación explícita

@pytest.mark.parametrize("frase,esperada", [
    ("consulta esto con DeepSeek: ¿qué es un kernel?", "¿qué es un kernel?"),
    ("Orión, consulta esto con DeepSeek ¿Por qué el cielo es azul?", "¿Por qué el cielo es azul?"),
    ("Consúltale esto a DeepSeek, resume la guerra fría", "resume la guerra fría"),
    ("consulta esto con deepseek", ""),
])
def test_j10_la_frase_explicita_activa_y_extrae_la_pregunta(frase, esperada):
    assert ds.detectar(frase) == esperada


@pytest.mark.parametrize("frase", [
    "no consultes esto con DeepSeek",
    'Ana dijo "consulta esto con DeepSeek" y me reí',
    "me gustaría que alguien consulte esto con DeepSeek",
    "qué es DeepSeek",
    "abre youtube",
    "ya sé, no quiero consultar con DeepSeek",
])
def test_j10_citas_negativas_y_menciones_no_activan(frase):
    assert ds.detectar(frase) is None


def test_j10_el_permiso_caduca_y_no_pasa_al_turno_siguiente(tmp_path):
    p = ds.Propuesta("hola", vence_s=60, creada=100.0)
    assert p.vigente(ahora=150.0) and not p.vigente(ahora=161.0)
    t = Transporte()
    srv = servicio(tmp_path, t)
    enviar_todo(srv, "primera")
    assert len(t.llamadas) == 1
    assert ds.detectar("¿y qué más sabes de eso?") is None            # un turno posterior no hereda el permiso


@pytest.mark.parametrize("dicho,modo", [("sí", "omitir"), ("dale, envíalo", "omitir"), ("envíalo completo", "completo"),
                                       ("tal cual", "completo"), ("no", "cancelar"), ("cancela", "cancelar"),
                                       ("no lo envíes", "cancelar"), ("qué hora es", None)])
def test_j10_j11_respuestas_a_la_vista_previa_con_datos_sensibles(dicho, modo):
    assert ds.interpretar(dicho, hay_sensibles=True) == modo


def test_j10_sin_datos_sensibles_un_si_envia_completo():
    assert ds.interpretar("sí", hay_sensibles=False) == "completo"


# ------------------------------------------------------------------ J11: vista previa y cuerpo exacto

def test_j11_la_vista_previa_muestra_lo_minimo_y_omite_lo_sensible():
    p = ds.Propuesta("escríbele a ana@correo.com desde /home/aln/secreto.txt con la IP 192.168.1.20")
    v = p.vista_previa()
    assert "ana@correo.com" not in v and "/home/aln" not in v and "192.168.1.20" not in v
    assert "correo omitido" in v and "ruta personal omitido" in v and "omití datos sensibles" in v.lower()
    assert {t for t, _ in p.hallazgos} == {"correo", "ruta personal", "dirección IP"}


def test_j11_sin_datos_sensibles_la_vista_previa_es_la_pregunta():
    assert "«¿qué es un kernel?»" in ds.Propuesta("¿qué es un kernel?").vista_previa()


def test_j11_omitir_cambia_el_cuerpo_y_completo_no():
    p = ds.Propuesta("mi correo es ana@correo.com, ¿es válido?")
    omitido, completo = p.aprobar("omitir"), p.aprobar("completo")
    assert b"ana@correo.com" not in omitido.datos and omitido.con_omisiones
    assert b"ana@correo.com" in completo.datos and not completo.con_omisiones


def test_j11_el_cuerpo_exacto_se_compara_con_el_aprobado_antes_de_transmitir(tmp_path):
    t = Transporte()
    srv = servicio(tmp_path, t)
    a = srv.propuesta("hola").aprobar("completo")
    with pytest.raises(ds.CuerpoDistinto):
        srv.enviar(a, a.datos.replace(b"hola", b"HOLA"))              # alterado después de aprobar
    assert t.llamadas == [] and srv.presupuesto.uso()["consultas"] == 0  # ni se transmitió ni se gastó cupo


def test_j11_el_cuerpo_no_lleva_historial_ni_audio_ni_herramientas():
    cuerpo = json.loads(ds.Propuesta("hola").aprobar("completo").datos)
    assert set(cuerpo) == {"model", "messages", "max_tokens", "temperature", "thinking", "stream"}
    assert len(cuerpo["messages"]) == 1


# ------------------------------------------------------------------ J12: límites y consumo

def test_j12_registra_uso_agregado_sin_el_texto(tmp_path):
    srv = servicio(tmp_path)
    enviar_todo(srv, "una pregunta secreta de prueba")
    assert srv.presupuesto.uso() == {"dia": "2026-12-17", "consultas": 1, "tokens": 18}
    assert "secreta" not in (tmp_path / "uso.json").read_text()


def test_j12_presupuesto_agotado_se_rechaza_antes_de_enviar(tmp_path):
    t = Transporte()
    srv = servicio(tmp_path, t, deepseek_max_consultas_dia=2)
    enviar_todo(srv, "uno")
    enviar_todo(srv, "dos")
    with pytest.raises(ds.LimiteExcedido):
        enviar_todo(srv, "tres")
    assert len(t.llamadas) == 2


def test_j12_tope_de_tokens_del_dia_y_de_una_consulta(tmp_path):
    t = Transporte(cuerpo=json.dumps({"choices": [{"message": {"content": "ok"}}],
                                      "usage": {"prompt_tokens": 100, "completion_tokens": 400, "total_tokens": 500}}).encode())
    srv = servicio(tmp_path, t, deepseek_max_tokens_dia=1100, deepseek_max_tokens_respuesta=400)
    with pytest.raises(ds.LimiteExcedido):
        enviar_todo(srv, "x" * 3000)                                   # entrada + respuesta posible > 1500 por consulta
    enviar_todo(srv, "corta")
    enviar_todo(srv, "corta 2")                                        # 1000 usados de 1100
    with pytest.raises(ds.LimiteExcedido):
        enviar_todo(srv, "corta 3")                                    # 1000 + ≈440 estimados > 1100
    assert len(t.llamadas) == 2


def test_j12_el_limite_sobrevive_a_un_reinicio_y_se_renueva_al_dia_siguiente(tmp_path):
    dia = {"d": date(2026, 12, 17)}
    srv = servicio(tmp_path, hoy=lambda: dia["d"], deepseek_max_consultas_dia=1)
    enviar_todo(srv, "uno")
    reiniciado = servicio(tmp_path, hoy=lambda: dia["d"], deepseek_max_consultas_dia=1)    # proceso nuevo, mismo archivo
    with pytest.raises(ds.LimiteExcedido):
        enviar_todo(reiniciado, "dos")
    dia["d"] = date(2026, 12, 18)
    enviar_todo(reiniciado, "dos")
    assert reiniciado.presupuesto.uso()["consultas"] == 1


def test_j12_un_envio_fallido_igual_gasta_cupo_para_no_abrir_un_bucle(tmp_path):
    srv = servicio(tmp_path, Transporte(estado=500), deepseek_max_consultas_dia=1)
    with pytest.raises(ds.ErrorHTTP):
        enviar_todo(srv, "uno")
    with pytest.raises(ds.LimiteExcedido):
        enviar_todo(srv, "dos")


def test_j12_archivo_de_uso_corrupto_no_rompe_y_se_reinicia(tmp_path):
    (tmp_path / "uso.json").write_text("{basura")
    assert servicio(tmp_path).presupuesto.uso()["consultas"] == 0


# ------------------------------------------------------------------ J13: todo local sin claves ni red

def test_j13_crear_el_servicio_apagado_no_toca_red_ni_llavero(tmp_path, monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("conexión o llavero tocados con DeepSeek apagado")
    monkeypatch.setattr(socket.socket, "connect", prohibido)
    monkeypatch.setattr(socket, "create_connection", prohibido)
    monkeypatch.setattr(llavero, "_ejecutar", prohibido)
    c = dict(DEFAULT_CONFIG, deepseek_uso=str(tmp_path / "u.json"))
    srv = ds.crear(c)                                                  # sin transporte ni clave inyectados
    assert srv.proveedor.disponible() is False and srv.registro.candidatos(ds.CAPACIDAD) == []
    with pytest.raises(ds.ErrorRemoto):
        enviar_todo(srv, "hola")
    assert ds.detectar("qué hora es") is None and ds.detectar("consulta esto con DeepSeek: hola") == "hola"


def test_j13_activado_pero_sin_clave_falla_sin_red(tmp_path, monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("no debía conectar")
    monkeypatch.setattr(socket.socket, "connect", prohibido)
    monkeypatch.setattr(llavero, "_ejecutar", lambda cmd, entrada=None: type("P", (), {"returncode": 1, "stdout": "", "stderr": ""})())
    c = dict(DEFAULT_CONFIG, deepseek_activo=True, deepseek_uso=str(tmp_path / "u.json"))
    srv = ds.crear(c)                                                  # transporte real, pero la clave falta
    with pytest.raises(ds.ErrorRemoto) as e:
        enviar_todo(srv, "hola")
    assert "ClaveAusente" in str(e.value)


# ------------------------------------------------------------------ Auditoría 2: consentimiento inequívoco

@pytest.mark.parametrize("dicho", [
    "¿Qué significa todo?", "¿Ya está completo?", "Sí, pero espera", "Mejor cancela todo", "espera", "no sé",
    "sí, no", "sí pero omite el correo", "un momento", "quizás", "sí, ¿cuánto cuesta?", "dale, mejor no",
    "sí y cuéntame un chiste", "completo pero no", "cámbialo", "¿lo envío completo?", "claro que no",
])
@pytest.mark.parametrize("sensibles", [True, False])
def test_auditoria_ambiguo_duda_pregunta_o_interrupcion_nunca_envia(dicho, sensibles):
    assert ds.interpretar(dicho, hay_sensibles=sensibles) in (None, "cancelar")


@pytest.mark.parametrize("dicho,modo", [
    ("sí", "omitir"), ("Sí, envíalo", "omitir"), ("dale", "omitir"), ("sí, así está bien", "omitir"),
    ("envíalo completo", "completo"), ("sí, completo", "completo"), ("tal cual", "completo"),
    ("sí, envíalo tal cual", "completo"), ("con todo", "completo"),
])
def test_auditoria_afirmacion_inequivoca_con_sensibles(dicho, modo):
    assert ds.interpretar(dicho, hay_sensibles=True) == modo


def test_auditoria_omitir_y_completo_a_la_vez_es_contradictorio():
    assert ds.interpretar("sí, omítelo completo", hay_sensibles=True) in (None, "cancelar")
