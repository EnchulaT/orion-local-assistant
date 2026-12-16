import numpy as np
from collections import deque

from audio.fast_wakeword import WakeWordFeeder


class OwwFalso:
    def __init__(self, scores):
        self.scores = iter(scores)
        self.prediction_buffer = {"bmo": deque([0.0])}
        self.resets = 0
        self.llamadas = 0

    def predict(self, chunk):
        self.llamadas += 1
        self.prediction_buffer["bmo"].append(next(self.scores))

    def reset(self):
        self.resets += 1


def voz():
    return np.full(512, 0.1, np.float32)


def test_dispara_al_superar_umbral():
    m = OwwFalso([0.1, 0.9])
    f = WakeWordFeeder(m, 0.5)
    res = [f.feed(voz()) for _ in range(5)]  # 2560 muestras = 2 chunks de 1280
    assert res.count(True) == 1 and m.resets == 1


def test_cabeza_sin_compuerta_recibe_silencio():
    m = OwwFalso([0.0] * 10)
    m.sin_compuerta = True
    f = WakeWordFeeder(m, 0.5)
    for _ in range(5):
        f.feed(np.zeros(512, np.float32))
    assert m.llamadas == 2


def test_silencio_no_llama_al_modelo():
    m = OwwFalso([])
    f = WakeWordFeeder(m, 0.5)
    for _ in range(10):
        assert f.feed(np.zeros(512, np.float32)) is False
    assert m.llamadas == 0


def test_ignora_activacion_muy_baja():
    m = OwwFalso([0.1, 0.9, 0.1, 0.1])
    m.sin_compuerta = True
    f = WakeWordFeeder(m, 0.5, pico_min=0.05)
    baja = np.full(512, 0.01, np.float32)
    baja[::2] = -0.01
    res = [f.feed(baja) for _ in range(5)]
    assert res.count(True) == 0 and m.resets == 1


def test_acepta_activacion_con_nivel():
    m = OwwFalso([0.1, 0.9])
    f = WakeWordFeeder(m, 0.5, pico_min=0.05)
    res = [f.feed(voz() * np.where(np.arange(512) % 2, 1, -1)) for _ in range(5)]
    assert res.count(True) == 1


def test_pico_considera_los_ultimos_dos_segundos():
    # «bmo» fuerte al principio y el disparo llega con la cola baja: se acepta.
    m = OwwFalso([0.1] * 10 + [0.9])
    m.sin_compuerta = True
    f = WakeWordFeeder(m, 0.5, pico_min=0.05)
    alta = np.tile(np.float32([0.3, -0.3]), 256)
    baja = np.tile(np.float32([0.01, -0.01]), 256)
    res = [f.feed(alta) for _ in range(5)] + [f.feed(baja) for _ in range(25)]
    assert res.count(True) == 1


def test_interrupcion_espera_el_puntaje_alto_sin_reiniciar():
    modelo = OwwFalso([0.71, 0.97])
    feeder = WakeWordFeeder(modelo, 0.65)
    frame = np.full(1280, 0.1, np.float32)
    assert not feeder.feed(frame, minimo=0.96)
    assert modelo.resets == 0
    assert feeder.feed(frame, minimo=0.96)
    assert modelo.resets == 1
