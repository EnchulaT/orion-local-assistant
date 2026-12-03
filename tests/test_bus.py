import numpy as np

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
