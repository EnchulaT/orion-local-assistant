"""J10–J13 por la ruta real del agente (`chat_and_respond`): consentimiento de un turno, vista previa, límites y
operación sin claves. El transporte es falso; el LLM local se sustituye por un marcador."""
import json
import socket
import threading
from datetime import date

import pytest

import tools
from core import deepseek as ds
from core import llavero
from core.comprension import ContextoIntencion
from core.config import load_config
from tests.test_agent import agent, bot  # noqa: F401
from tests.test_deepseek import CLAVE, Transporte


@pytest.fixture(scope="module", autouse=True)
def catalogo():
    tools.load_user_tools(load_config())


@pytest.fixture
def turno(agent, tmp_path, monkeypatch):  # noqa: F811
    """Devuelve decir(texto) -> lo que dijo el agente, con DeepSeek activado y transporte falso."""
    t = Transporte()
    b = bot(agent, session_memory=[], dicho_en_turno=[], intencion=ContextoIntencion(), plan_pendiente=None,
            thinking_sound_active=threading.Event(), permanent_memory=[{"role": "system"}], tools_supported=True, _fallo=False)
    b._cerrar_turno = lambda *a, **k: None
    b._turno_router = lambda texto: False
    b._turno_llm = lambda texto: b.dichos.append("[LLM] " + texto) or True
    b.permisos.verificar = lambda: True
    for k, v in {"deepseek_activo": True, "deepseek_uso": str(tmp_path / "uso.json"), "generic_tools_enabled": True}.items():
        monkeypatch.setitem(agent.CURRENT_CONFIG, k, v)
    b._servicio_deepseek = ds.crear(agent.CURRENT_CONFIG, transporte=t, obtener_clave=lambda: CLAVE,
                                    hoy=lambda: date(2026, 12, 17))

    def decir(texto):
        b.dichos.clear()
        b.chat_and_respond(texto)
        return " ".join(map(str, b.dichos))
    decir.transporte, decir.bot, decir.config = t, b, agent.CURRENT_CONFIG
    return decir


def test_consulta_con_vista_previa_y_permiso_envia_una_vez(turno):
    dicho = turno("consulta esto con DeepSeek: ¿qué es un kernel?")
    assert "«¿qué es un kernel?»" in dicho and turno.transporte.llamadas == []      # antes del sí no sale nada
    assert turno("sí").startswith("DeepSeek dice: Respuesta de prueba.")
    assert len(turno.transporte.llamadas) == 1
    cuerpo = json.loads(turno.transporte.llamadas[0][2])
    assert cuerpo["messages"] == [{"role": "user", "content": "¿qué es un kernel?"}]    # ni historial ni sistema


def test_el_permiso_es_de_un_turno_el_siguiente_va_al_llm_local(turno):
    turno("consulta esto con DeepSeek: hola qué tal")
    turno("sí")
    assert turno("¿y qué más sabes de eso?").startswith("[LLM]")
    assert len(turno.transporte.llamadas) == 1


def test_cancelar_o_callar_no_envia_nada(turno):
    turno("consulta esto con DeepSeek: ¿cuánto es 2 más 2?")
    assert "no envié nada" in turno("no")
    turno("consulta esto con DeepSeek: ¿cuánto es 3 más 3?")
    assert turno("cuéntame algo cualquiera") == "[LLM] cuéntame algo cualquiera"   # ajeno: no es respuesta, sigue su camino
    assert turno("sí") == "[LLM] sí"                                # y el permiso ya venció: nada se envía después
    assert turno.transporte.llamadas == []


def test_negativa_y_cita_no_activan(turno):
    assert turno("no consultes esto con DeepSeek").startswith("[LLM]")
    assert turno('él dijo "consulta esto con DeepSeek: hola"').startswith("[LLM]")
    assert turno.transporte.llamadas == []


def test_datos_sensibles_se_omiten_salvo_que_pidas_completo(turno):
    dicho = turno("consulta esto con DeepSeek: ¿es válido ana@correo.com?")
    assert "ana@correo.com" not in dicho and "omitido" in dicho
    turno("sí")
    assert b"ana@correo.com" not in turno.transporte.llamadas[0][2]
    turno("consulta esto con DeepSeek: ¿es válido ana@correo.com?")
    turno("envíalo completo")
    assert b"ana@correo.com" in turno.transporte.llamadas[1][2]


def test_apagado_no_envia_nada_ni_pide_permiso(turno):
    turno.config["deepseek_activo"] = False
    assert "apagado" in turno("consulta esto con DeepSeek: hola")
    assert turno.transporte.llamadas == [] and not turno.bot.pregunta.pendiente()


def test_presupuesto_agotado_se_avisa_antes_de_pedir_permiso(turno):
    turno.bot._servicio_deepseek.presupuesto.max_consultas_dia = 0
    dicho = turno("consulta esto con DeepSeek: hola")
    assert "No lo envié" in dicho and not turno.bot.pregunta.pendiente() and turno.transporte.llamadas == []


def test_un_fallo_remoto_se_dice_sin_clave_y_el_agente_sigue(turno):
    turno.bot._servicio_deepseek.proveedor._transporte = Transporte(estado=500, cuerpo=CLAVE.encode())
    turno("consulta esto con DeepSeek: hola")
    dicho = turno("sí")
    assert "No pude consultar a DeepSeek" in dicho and CLAVE not in dicho
    assert turno("qué hora es") != ""


def test_j13_todo_local_sin_clave_ni_red_en_el_resto_de_turnos(turno, monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("red o llavero tocados en un turno local")
    monkeypatch.setattr(socket.socket, "connect", prohibido)
    monkeypatch.setattr(llavero, "_ejecutar", prohibido)
    turno.config["deepseek_activo"] = False
    turno.bot._servicio_deepseek = None
    assert turno("hola cómo estás") != ""                       # lo atiende un atajo o el LLM local
    assert turno.bot._servicio_deepseek is None                  # ni siquiera se construyó


# ------------------------------------------------------------------ Auditoría 2

@pytest.mark.parametrize("respuesta", ["¿Qué significa todo?", "¿Ya está completo?", "Sí, pero espera", "Mejor cancela todo",
                                       "espera", "no sé"])
def test_auditoria_respuestas_dudosas_no_transmiten_por_chat_and_respond(turno, respuesta):
    turno("consulta esto con DeepSeek: ¿es válido ana@correo.com?")
    turno(respuesta)
    assert turno.transporte.llamadas == []


def test_auditoria_otra_voz_no_autoriza_el_envio(turno):
    turno("consulta esto con DeepSeek: ¿qué es un kernel?")
    turno.bot.permisos.verificar = lambda: False
    assert "no envié nada" in turno("sí")
    assert turno.transporte.llamadas == []


def test_auditoria_el_celular_no_autoriza_el_envio(turno):
    turno("consulta esto con DeepSeek: ¿qué es un kernel?")
    turno.bot.salida_remota = []
    try:
        turno("sí")
    finally:
        turno.bot.salida_remota = None
    assert turno.transporte.llamadas == []


def test_auditoria_una_confirmacion_vieja_no_autoriza_otra_consulta(turno):
    turno("consulta esto con DeepSeek: primera")
    turno("sí")
    turno("consulta esto con DeepSeek: segunda")
    assert len(turno.transporte.llamadas) == 1          # el «sí» anterior no se hereda


def test_auditoria_sin_internet_no_llama_aunque_deepseek_este_activo(turno):
    turno.config["internet"] = False
    try:
        dicho = turno("consulta esto con DeepSeek: ¿qué es un kernel?")
        assert "sin internet" in dicho and not turno.bot.pregunta.pendiente()
        assert turno.transporte.llamadas == []
        # y aunque la pregunta ya estuviera abierta cuando se apagó internet:
        turno.config["internet"] = True
        turno("consulta esto con DeepSeek: ¿qué es un kernel?")
        turno.config["internet"] = False
        assert "sin internet" in turno("sí")
        assert turno.transporte.llamadas == []
    finally:
        turno.config["internet"] = True


def test_auditoria_servicio_directo_sin_internet_ni_reserva_cupo(tmp_path):
    t = Transporte()
    cfg = dict(load_config(), deepseek_activo=True, internet=False, deepseek_uso=str(tmp_path / "uso.json"))
    srv = ds.crear(cfg, transporte=t, obtener_clave=lambda: CLAVE)
    ap = srv.propuesta("hola").aprobar("completo")
    with pytest.raises(ds.ErrorRemoto):
        srv.enviar(ap, ap.datos)
    assert t.llamadas == [] and srv.presupuesto.uso()["consultas"] == 0
