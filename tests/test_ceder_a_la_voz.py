"""R07: un trabajo pesado ya iniciado cede ante la voz (congela el paso de modelo, lo suelta si la charla se alarga y
repite ese paso al volver) sin duplicar efectos, sin inanición y respetando la cancelación."""
import os
import signal
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from core import trabajador
from core.trabajos import ColaTrabajos, Procesador, TrabajoCancelado
from llm import llamacpp
from llm.llamacpp import Servidor

CFG = {"encargar_activo": True, "encargar_modelo": __file__, "llm_backend": "llamacpp",
       "ram_limite_mib": 10**9, "encargar_max_pasos": 4}


def esperar(cond, s=5.0):
    fin = time.monotonic() + s
    while time.monotonic() < fin:
        if cond():
            return True
        time.sleep(0.01)
    return False


class Voz:
    activa = False


def cola_con(tmp_path, procesar, voz, **kw):
    kw.setdefault("liberar_tras_s", 0.3)
    return ColaTrabajos(tmp_path / "c.db", procesar, lambda *_: None, ocupado=lambda: voz.activa, **kw)


class Servidor_falso:
    """Un llama-server de mentira: `chat` espera `soltar` (un paso largo) y se cae si lo detienen."""
    def __init__(self, pasos):
        self.pasos, self.llamadas, self.eventos = list(pasos), 0, []
        self.soltar, self.detenido = threading.Event(), threading.Event()
        self.en_chat = threading.Event()

    def chat(self, **kw):
        self.llamadas += 1
        self.en_chat.set()
        self.detenido.clear()
        paso = self.pasos[min(self.llamadas, len(self.pasos)) - 1]
        if paso.get("largo"):
            while not self.soltar.wait(0.02):
                if self.detenido.is_set():
                    raise ConnectionError("servidor detenido")
        return {"message": paso["msg"]}

    def congelar(self):
        self.eventos.append("congelar")

    def descongelar(self):
        self.eventos.append("descongelar")

    def detener(self):
        self.eventos.append("detener")
        self.detenido.set()


LLAMADA = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "memoria_ram", "arguments": {}}}]}
FINAL = {"role": "assistant", "content": "Todo bien."}


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    ejecuciones = []
    monkeypatch.setattr(trabajador, "ejecutar", lambda n, a: ejecuciones.append(n) or "ok")
    voz = Voz()
    srv = Servidor_falso([{"largo": True, "msg": LLAMADA}, {"largo": False, "msg": LLAMADA},
                          {"largo": False, "msg": FINAL}])
    monkeypatch.setattr(llamacpp, "servidor_trabajador", lambda cfg: srv)
    cola = cola_con(tmp_path, Procesador(CFG, None), voz)
    return SimpleNamespace(cola=cola, voz=voz, srv=srv, ejecuciones=ejecuciones)


def en_curso(cola, tipo="encargo"):
    """Un trabajo real «en curso» como el que tendría `paso()`."""
    ident = cola.agregar(tipo, "x")
    with cola._db() as db:
        db.execute("UPDATE trabajos SET estado='en curso' WHERE id=?", (ident,))
    cola._actual = (ident, tipo)
    return ident


def _correr(m):
    m.cola.agregar("encargo", "revisa el disco")
    hilo = threading.Thread(target=m.cola.paso)
    hilo.start()
    return hilo


def test_el_procesador_queda_unido_a_la_cola(mundo):
    assert mundo.cola.procesar.cola is mundo.cola


def test_voz_entra_a_mitad_de_un_paso_lo_congela_y_lo_reanuda_sin_repetir(mundo):
    hilo = _correr(mundo)
    assert mundo.srv.en_chat.wait(3)
    mundo.voz.activa = True
    assert esperar(lambda: "congelar" in mundo.srv.eventos)
    time.sleep(0.1)
    assert "descongelar" not in mundo.srv.eventos and "detener" not in mundo.srv.eventos
    mundo.voz.activa = False
    assert esperar(lambda: "descongelar" in mundo.srv.eventos)
    mundo.srv.soltar.set()
    hilo.join(5)
    fila = mundo.cola.recientes()[0]
    assert fila["estado"] == "hecho" and "Todo bien" in fila["resultado"]
    assert mundo.srv.llamadas == 3 and mundo.srv.eventos[:-1].count("detener") == 0    # el último es el de siempre, al acabar
    assert len(mundo.ejecuciones) == 2          # una herramienta por cada llamada del modelo, ninguna repetida
    assert mundo.cola.metricas["pausas"] >= 1 and mundo.cola.metricas["liberados"] == 0


def test_charla_larga_suelta_el_modelo_y_repite_solo_el_paso_en_vuelo(mundo):
    hilo = _correr(mundo)
    assert mundo.srv.en_chat.wait(3)
    mundo.voz.activa = True
    assert esperar(lambda: "detener" in mundo.srv.eventos)          # pasados liberar_tras_s
    mundo.srv.soltar.set()
    assert mundo.ejecuciones == []                                  # nada corrió mientras hablabas
    mundo.voz.activa = False
    hilo.join(5)
    fila = mundo.cola.recientes()[0]
    assert fila["estado"] == "hecho"
    assert mundo.srv.llamadas == 3                                  # el paso 1 se abortó y se repitió (2.ª llamada)
    assert len(mundo.ejecuciones) == 1                              # una herramienta, sin efectos duplicados
    assert mundo.cola.metricas["liberados"] >= 1


def test_cancelar_mientras_cede_abandona_sin_anunciar(mundo):
    hilo = _correr(mundo)
    assert mundo.srv.en_chat.wait(3)
    mundo.voz.activa = True
    assert esperar(lambda: "congelar" in mundo.srv.eventos)
    ident = mundo.cola.recientes()[0]["id"]
    assert mundo.cola.cancelar(ident)
    hilo.join(5)
    assert not hilo.is_alive()
    fila = mundo.cola.recientes()[0]
    assert fila["estado"] == "cancelado" and mundo.ejecuciones == []
    assert "detener" in mundo.srv.eventos


def test_punto_de_pausa_bloquea_mientras_hay_voz_y_cuenta_la_espera(tmp_path):
    voz = Voz()
    cola = cola_con(tmp_path, lambda *a: "ok", voz)
    en_curso(cola)
    voz.activa = True
    threading.Timer(0.3, lambda: setattr(voz, "activa", False)).start()
    espera = cola.punto_de_pausa()
    assert 0.25 <= espera < 2 and cola.metricas["pausas"] == 1


def test_lo_ligero_no_cede(tmp_path):
    voz = Voz()
    voz.activa = True
    cola = cola_con(tmp_path, lambda *a: "ok", voz)
    en_curso(cola, "memoria")
    assert not cola.debe_ceder()
    t = time.monotonic()
    cola.punto_de_pausa()
    assert time.monotonic() - t < 0.2


def test_la_revision_de_recordatorios_tambien_cuenta_como_pesada(tmp_path):
    cola = cola_con(tmp_path, lambda *a: "ok", Voz())
    assert {"encargo", "recordatorio"} <= set(cola.pesados) and "memoria" not in cola.pesados


def test_sin_inanicion_un_trabajo_cede_como_maximo_pausa_max(tmp_path):
    voz = Voz()
    voz.activa = True
    cola = cola_con(tmp_path, lambda *a: "ok", voz, pausa_max_s=0.4)
    en_curso(cola)
    t = time.monotonic()
    while cola.debe_ceder() and time.monotonic() - t < 5:
        cola.punto_de_pausa()
    assert 0.35 <= time.monotonic() - t < 2 and not cola.debe_ceder()      # después sigue aunque haya voz


def test_sin_inanicion_un_pendiente_retenido_arranca_tras_retencion_max(tmp_path):
    hechos, reloj = [], [0.0]
    cola = ColaTrabajos(tmp_path / "c.db", lambda t, x, d: hechos.append(x) or "ok", lambda *_: None,
                        reloj=lambda: reloj[0], conversacion_s=45.0, retencion_max_s=100.0)
    cola.agregar("encargo", "pesado")
    cola.hay_conversacion()
    assert not cola.paso() and hechos == []                  # retenido por la charla
    for t in (30, 60, 90):                                   # la charla sigue (cada turno la renueva)
        reloj[0] = t
        cola.hay_conversacion()
        assert not cola.paso()
    reloj[0] = 120
    cola.hay_conversacion()
    assert cola.paso() and hechos == ["pesado"]               # ya esperó 100 s: arranca aunque haya charla


def test_congelar_y_descongelar_un_proceso_real():
    proceso = subprocess.Popen(["sleep", "30"])
    try:
        s = Servidor.__new__(Servidor)
        s.proceso = proceso

        def estado():
            return open(f"/proc/{proceso.pid}/stat").read().rsplit(")", 1)[1].split()[0]
        assert s.congelar() and esperar(lambda: estado() == "T")
        assert s.descongelar() and esperar(lambda: estado() in ("S", "R"))
        s.proceso = None
        assert not s.congelar()
    finally:
        proceso.kill()
        proceso.wait()
