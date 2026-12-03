import numpy as np

from audio.endpointing import FIN
from benchmarks.benchmark_turn import evaluar_archivo


class VadFalso:
    """Marca voz en los frames 0–9 del audio original."""

    def __init__(self):
        self.i = 0

    def reset(self):
        self.i = 0

    def is_speech(self, frame):
        self.i += 1
        return self.i - 1 < 10


class EndpointerFalso:
    """Devuelve FIN en el sexto frame que recibe (índice 5)."""

    def __init__(self):
        self.n = 0

    def feed(self, frame):
        self.n += 1
        return FIN if self.n == 6 else "hablando"


def test_corte_antes_de_la_ultima_voz_es_prematuro():
    audio = np.zeros(20 * 512, np.float32)
    r = evaluar_archivo(audio, EndpointerFalso, VadFalso())
    assert r["fin_frame"] == 5 and r["prematuro"] is True
    assert r["retraso_ms"] == (5 - 9) * 32
