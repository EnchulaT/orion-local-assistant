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
