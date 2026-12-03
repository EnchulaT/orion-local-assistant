"""TranscriptorEnVivo con un STT falso (sin modelo)."""
import numpy as np

from audio.stt_nemotron import TranscriptorEnVivo


class STTFalso:
    def __init__(self, falla=False):
        self.recibido = []
        self.falla = falla

    def iniciar(self):
        return "stream"

    def alimentar(self, stream, muestras, sr):
        if self.falla:
            raise RuntimeError("boom")
        self.recibido.append(len(muestras))

    def terminar(self, stream, sr):
        return f"{sum(self.recibido)} muestras"


def test_procesa_todos_los_frames_y_devuelve_el_texto():
    stt = STTFalso()
    t = TranscriptorEnVivo(stt)
    for _ in range(5):
        t.alimentar(np.zeros(512, np.float32))
    assert t.terminar() == "2560 muestras"


def test_un_error_del_motor_da_none():
    t = TranscriptorEnVivo(STTFalso(falla=True))
    t.alimentar(np.zeros(512, np.float32))
    assert t.terminar() is None


def test_texto_vacio_da_none():
    stt = STTFalso()
    stt.terminar = lambda stream, sr: ""
    assert TranscriptorEnVivo(stt).terminar() is None


def test_descartar_no_bloquea():
    t = TranscriptorEnVivo(STTFalso())
    t.alimentar(np.zeros(512, np.float32))
    t.descartar()
    t._hilo.join(2)
    assert not t._hilo.is_alive()


def test_record_from_bus_alimenta_desde_la_voz_menos_el_margen(tmp_path, monkeypatch):
    """El oyente no recibe el audio previo a la voz salvo el margen (Nemotron empeora con él)."""
    import queue
    import types

    from audio import fast_recorder as rec
    from audio.endpointing import ESPERANDO, FIN, HABLANDO

    monkeypatch.setattr(rec, "play_sound_async", lambda *a, **k: None)

    class Bus:
        def subscribe(self, preroll_s=0):
            q = queue.Queue()
            for i in range(20):
                q.put(np.full(512, i, np.float32))
            return q

        def unsubscribe(self, q):
            pass

    class Endpointer:  # voz confirmada en el frame 10 (empezó en el 8); FIN en el 15
        primer_voz = ultima_voz = None

        def __init__(self):
            self.n = 0

        def feed(self, frame):
            i, self.n = self.n, self.n + 1
            if i < 10:
                return ESPERANDO
            self.primer_voz, self.ultima_voz = 8, min(i, 13)
            return FIN if i == 15 else HABLANDO

    class Oyente:
        def __init__(self):
            self.frames = []

        def alimentar(self, frame):
            self.frames.append(int(frame[0]))

    ctx = types.SimpleNamespace(exiting=False, turn_latency=None, get_random_sound=lambda d: None)
    oyente = Oyente()
    rec.record_from_bus(ctx, Bus(), Endpointer(), {}, str(tmp_path / "t.wav"),
                        oyente=oyente, oyente_margen_frames=3)
    assert oyente.frames == list(range(5, 16))
