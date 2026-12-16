"""A10: captura (AudioBus), síntesis (ColaTTS) y efectos (tocar_audio) son flujos independientes:
solapados, parar o fallar uno conserva a los otros dos."""
import threading
import time
from contextlib import contextmanager

import numpy as np
import pytest

from audio import fast_tts
from audio.bus import FRAME_SAMPLES, AudioBus
from tests.test_cola_tts import Ctx, cola_con, esperar


class Micro:
    """Un micrófono simulado: un hilo que llama al callback del bus mientras `activo` esté encendido."""

    def __init__(self):
        self.callback, self.activo, self.enviados = None, threading.Event(), 0
        self._fin = threading.Event()

    def fabrica(self, **kw):
        self.callback = kw["callback"]
        hilo = threading.Thread(target=self._alimentar, args=(kw["blocksize"],), daemon=True)
        hilo.start()

        @contextmanager
        def stream():
            yield object()
            self._fin.set()
        return stream()

    def _alimentar(self, bloque):
        self.activo.set()
        while not self._fin.is_set():
            self.callback(np.full((bloque, 1), 0.01, np.float32), bloque, None, None)
            self.enviados += 1
            time.sleep(0.004)


class SalidaEfectos:
    """Sustituye sd.OutputStream: cuenta efectos que empezaron/terminaron y puede fallar al abrir."""

    def __init__(self, dur_s=0.0, falla=False):
        self.dur_s, self.falla = dur_s, falla
        self.empezados, self.terminados, self.simultaneos_max, self._ahora = 0, 0, 0, 0
        self._candado = threading.Lock()

    def __call__(self, **kw):
        if self.falla:
            raise RuntimeError("sin salida")
        return self

    def __enter__(self):
        with self._candado:
            self.empezados += 1
            self._ahora += 1
            self.simultaneos_max = max(self.simultaneos_max, self._ahora)
        return self

    def write(self, datos):
        time.sleep(self.dur_s)

    def stop(self):
        pass

    def __exit__(self, *a):
        with self._candado:
            self._ahora -= 1
            self.terminados += 1


@pytest.fixture
def efectos(monkeypatch):
    salida = SalidaEfectos(dur_s=0.15)
    monkeypatch.setattr(fast_tts.sd, "OutputStream", salida)
    monkeypatch.setattr(fast_tts, "dispositivo_salida", lambda ctx: None)
    monkeypatch.setattr(fast_tts, "_get_output_rate_for", lambda sr, device=None: (sr, False))
    return salida


def efecto(ctx, hilo=True):
    audio = np.ones(100, np.int16)
    if not hilo:
        fast_tts.tocar_audio(ctx, audio, 1000)
        return None
    t = threading.Thread(target=fast_tts.tocar_audio, args=(ctx, audio, 1000), daemon=True)
    t.start()
    return t


def arrancar_bus():
    micro = Micro()
    bus = AudioBus(stream_factory=micro.fabrica)
    assert bus.start()
    cola = bus.subscribe(maxsize=1000)
    assert micro.activo.wait(1)
    return micro, bus, cola


def frames(cola):
    n = 0
    while not cola.empty():
        cola.get_nowait()
        n += 1
    return n


def test_los_tres_solapados_terminan_completos(efectos):
    ctx, streams, sintesis = Ctx(), [], []
    ctx.tts_queue.extend(["uno", "dos"])
    micro, bus, cola = arrancar_bus()
    tts = cola_con(ctx, streams, sintesis)
    try:
        fx = efecto(ctx)
        assert esperar(lambda: ctx.dicho_en_turno == ["uno", "dos"] and not ctx.tts_active.is_set())
        fx.join(2)
        assert efectos.terminados == efectos.empezados == 1
        assert len(streams) == 1 and len(streams[0].muestras()) == 400
        assert frames(cola) > 5 and bus.error is None
    finally:
        tts.detener()
        bus.stop()


def test_parar_la_sintesis_conserva_captura_y_efectos(efectos):
    ctx, streams = Ctx(), []
    ctx.tts_queue.extend(["uno", "dos", "tres"])
    micro, bus, cola = arrancar_bus()
    tts = cola_con(ctx, streams, [], lento_s=0.05)
    try:
        fx = efecto(ctx)
        ctx.interrupted.set()                      # el usuario interrumpe la voz
        tts.detener()
        antes = frames(cola)
        fx.join(2)
        time.sleep(0.1)
        assert efectos.terminados == 1             # el efecto no se enteró
        assert frames(cola) > 0 and micro.enviados > antes   # y el micrófono siguió entregando
    finally:
        bus.stop()


def test_parar_la_captura_conserva_sintesis_y_efectos(efectos):
    ctx, streams = Ctx(), []
    ctx.tts_queue.extend(["uno", "dos"])
    micro, bus, cola = arrancar_bus()
    tts = cola_con(ctx, streams, [])
    try:
        bus.stop()
        fx = efecto(ctx)
        assert esperar(lambda: ctx.dicho_en_turno == ["uno", "dos"] and not ctx.tts_active.is_set())
        fx.join(2)
        assert efectos.terminados == 1 and streams[-1].cierre == "drenado"
    finally:
        tts.detener()


def test_un_efecto_que_falla_no_afecta_a_los_otros(efectos, monkeypatch):
    efectos.falla = True
    ctx, streams = Ctx(), []
    ctx.tts_queue.append("uno")
    micro, bus, cola = arrancar_bus()
    tts = cola_con(ctx, streams, [])
    try:
        efecto(ctx, hilo=False)                    # se traga el error y vuelve
        assert esperar(lambda: ctx.dicho_en_turno == ["uno"])
        assert esperar(lambda: not cola.empty())
    finally:
        tts.detener()
        bus.stop()


def test_la_interrupcion_de_voz_no_corta_un_efecto_en_curso(efectos):
    ctx = Ctx()
    ctx.interrupted.set()
    efecto(ctx, hilo=False)
    assert efectos.terminados == 1


def test_dos_efectos_se_serializan_y_la_voz_espera_al_efecto_de_acuse(efectos):
    ctx, streams = Ctx(), []
    ack = efecto(ctx)
    ctx._ack_thread = ack                          # como play_sound_async: el ACK va antes de la voz
    segundo = efecto(ctx)
    ctx.tts_queue.append("hola")
    tts = cola_con(ctx, streams, [])
    try:
        assert esperar(lambda: ctx.dicho_en_turno == ["hola"])
        segundo.join(2)
        assert efectos.simultaneos_max == 1        # nunca dos streams de efecto a la vez
        assert efectos.terminados >= 1
    finally:
        tts.detener()
