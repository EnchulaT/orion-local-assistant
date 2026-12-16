from contextlib import nullcontext
from types import SimpleNamespace

import numpy as np
import pytest

from audio.bus import AudioBus, FrameAssembler, FRAME_SAMPLES


def frame(v):
    return np.full(FRAME_SAMPLES, v, dtype=np.float32)


def test_assembler_corta_en_512_y_guarda_sobrante():
    a = FrameAssembler()
    assert a.feed(np.zeros(700, np.float32)) and len(a.feed(np.zeros(324, np.float32))) == 1


def test_subscribe_con_preroll_entrega_frames_recientes():
    bus = AudioBus(stream_factory=lambda **k: None)
    for i in range(40):
        bus._publish(frame(i))
    q = bus.subscribe(preroll_s=0.32)  # 10 frames
    vistos = [q.get_nowait()[0] for _ in range(10)]
    assert vistos == list(range(30, 40)) and q.empty()


def test_cola_llena_descarta_el_mas_viejo():
    bus = AudioBus(stream_factory=lambda **k: None)
    q = bus.subscribe(maxsize=3)
    for i in range(5):
        bus._publish(frame(i))
    assert [q.get_nowait()[0] for _ in range(3)] == [2, 3, 4] and bus.descartados == 2


def test_start_falla_devuelve_false():
    def roto(**k):
        raise RuntimeError("sin micrófono")
    bus = AudioBus(stream_factory=roto)
    assert bus.start() is False and "sin micrófono" in str(bus.error)


def test_historia_separada_no_repite_frames_al_volver_a_escuchar():
    bus = AudioBus()
    for i in range(50):
        bus._publish(frame(i))
    q, historia = bus.subscribe_with_history(16 * 1280)
    bus._publish(frame(50))
    assert [f[0] for f in historia] == list(range(10, 50))
    assert q.get_nowait()[0] == 50 and q.empty()
    bus.unsubscribe(q)


@pytest.mark.parametrize(("stream", "tasa", "bloque", "latencia"), [
    (SimpleNamespace(samplerate=15999.5, blocksize=256, latency=0.0125),
     "15999.5 Hz", "256", "12.50 ms"),
    (object(), "desconocida", "desconocido", "desconocida"),
])
def test_diagnostico_de_arranque(stream, tasa, bloque, latencia, capsys):
    bus = AudioBus(ring_seconds=1, stream_factory=lambda **kw: nullcontext(stream))
    try:
        assert bus.start()
        salida = capsys.readouterr().out
        assert f"Frecuencia solicitada 16000 Hz, efectiva {tasa}" in salida
        assert f"Bloque solicitado 512 muestras, bloque del stream {bloque}" in salida
        assert f"Latencia de entrada {latencia}" in salida
        assert "Cola de entrada 200 bloques, anillo 31 frames" in salida
    finally:
        bus.stop()


@pytest.mark.parametrize("desbordamiento, saturada", [
    (False, False), (True, False), (False, True), (True, True),
])
def test_perdidas_entrada_independientes(desbordamiento, saturada, capsys):
    bus = AudioBus()
    anterior = frame(-1)
    if saturada:
        for _ in range(bus._in_q.maxsize):
            bus._in_q.put_nowait(anterior)
    muestras = np.arange(FRAME_SAMPLES, dtype=np.float32)
    estado = SimpleNamespace(input_overflow=desbordamiento, input_underflow=True)
    bus._callback(muestras[:, None], len(muestras), None, estado)
    assert bus.desbordamientos_entrada == int(desbordamiento)
    assert bus.bloques_entrada_descartados == int(saturada)
    assert bus.descartados == 0
    if saturada:
        for _ in range(bus._in_q.maxsize):
            assert bus._in_q.get_nowait() is anterior
    else:
        recibido = bus._in_q.get_nowait()
        np.testing.assert_array_equal(recibido, muestras)
        assert not np.shares_memory(recibido, muestras)
    assert bus._in_q.empty()
    assert capsys.readouterr() == ("", "")


def test_descartes_por_suscriptor():
    bus = AudioBus()
    lenta = bus.subscribe(maxsize=1)
    rapida, _ = bus.subscribe_with_history(0)
    for i in range(3):
        bus._publish(frame(i))
        np.testing.assert_array_equal(rapida.get_nowait(), frame(i))
    np.testing.assert_array_equal(lenta.get_nowait(), frame(2))
    assert lenta.descartados == bus.descartados == 2
    assert rapida.descartados == 0
    assert bus.desbordamientos_entrada == bus.bloques_entrada_descartados == 0
