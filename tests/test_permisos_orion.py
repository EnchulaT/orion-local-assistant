import json
from types import SimpleNamespace

import numpy as np
import pytest

from audio import fast_recorder, hablante
from core.bitacora import guardar, registro, ultimos
from core.latency import TurnLatency
from core.permisos import Permisos, confirmar_pantalla
from core.recordatorios import Almacen, interpretar
from tools import recordatorios


def test_audio_en_memoria(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(fast_recorder, "play_sound_async", lambda *args: None)
    sonido = fast_recorder.save_audio_buffer(SimpleNamespace(get_random_sound=lambda _: None),
                                             [np.zeros(16000)], None)
    for _ in range(2):
        audio, sr = hablante.leer_wav(sonido)
        assert sr == 16000 and len(audio) == sr
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("valor,permiso", [(None,"denegado"), (0.2,"denegado"), (0.95,"voz"),
                                            (float("nan"),"denegado"), (float("inf"),"denegado")])
def test_voz_por_turno(monkeypatch, valor, permiso):
    monkeypatch.setattr(hablante, "leer_wav", lambda _: (np.zeros(16000), 16000))
    p = Permisos({"voz_orden_min":0.9}, pantalla=lambda *args:False)
    p.verificador = SimpleNamespace(parecido=lambda *_:valor)
    p.iniciar("WAKE", b"voz")
    assert p.decidir("tv_encender", {}) == permiso
    for accion in ("olvidar", "send_whatsapp", "pagar", "herramienta_nueva", "borrar_historial"):
        assert p.decidir(accion, {}) == "denegado"
    for origen in ("COLA", "REMOTO"):
        p.iniciar(origen, b"voz")
        assert p.decidir("tv_encender", {}) == "denegado"
        assert p.confirmar_sistema("system_reboot") == "denegado"


def test_pantalla_falla_cerrada(monkeypatch):
    def fallo(*args, **kwargs):
        raise FileNotFoundError()
    monkeypatch.setattr("subprocess.run", fallo)
    assert not confirmar_pantalla("olvidar", {"dato":"texto"}, "WAKE")
    p = Permisos({"internet":False})
    assert p.decidir("search_web", {}) == "sin internet"
    assert p.decidir("consultar_calendario", {}) == "sin internet"
    assert p.decidir("abrir_app", {"app":"Google"}) == "sin internet"
    assert p.decidir("get_time", {}) == "lectura"


def test_bitacora_sin_audio_lectura_limitada(tmp_path):
    ruta = tmp_path / "log.jsonl"
    lat = TurnLatency()
    lat.mark("fin_habla", 10)
    lat.mark("stt_listo", 10.35)
    lat.set_ruta("router")
    for texto in ("uno", "dos"):
        guardar(ruta, registro(lat, "WAKE", texto, "Nemotron", "completo", []))
    with ruta.open("a") as f:
        f.write('{"texto":')
    ultimo, = ultimos(ruta, 1)
    assert ultimo["texto"] == "dos" and ultimo["ms"]["stt_listo"] == 350
    assert ultimo["rss_mib"] > 0 and "audio" not in ultimo and ultimo["ruta"] == "router"
    assert ruta.stat().st_mode & 0o077 == 0


def test_borrar_por_nombre_o_numero_necesita_pantalla(tmp_path,monkeypatch):
    almacen = Almacen(str(tmp_path / "r.json"))
    monkeypatch.setitem(recordatorios._estado, "almacen", almacen)
    almacen.agregar(interpretar("recuérdame comprar leche"))
    preguntas, vistas = [], []
    ctx = SimpleNamespace(preguntar=preguntas.append, confirmar_en_pantalla=lambda _, args:vistas.append(args))
    recordatorios.handle_quitar({"texto":"quita el recordatorio de comprar leche"}, ctx)
    recordatorios.handle_completar({"texto":"tacha comprar leche"}, ctx)
    recordatorios.handle_quitar({"texto":"quita el recordatorio 1"}, ctx)
    preguntas[-1]("sí")
    assert len(vistas) == 3 and len(almacen.activos()) == 1
    assert all("comprar leche" in str(datos) for datos in vistas)
