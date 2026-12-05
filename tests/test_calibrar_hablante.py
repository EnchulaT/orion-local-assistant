import numpy as np

import benchmarks.calibrar_hablante as ch


def test_ventanas_solo_con_sonido():
    sr = 16000
    audio = np.zeros(9 * sr, np.float32)
    t = np.arange(3 * sr) / sr
    audio[3 * sr:6 * sr] = (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    v = ch.ventanas(audio, sr, segundos=3.0, nivel_min=0.04)
    assert len(v) == 1
    assert len(v[0]) == 3 * sr


def test_tabla_porcentajes():
    filas = ch.tabla([0.8, 0.6], [0.7, 0.2], [0.5, 0.75])
    assert filas == [(0.5, 100, 50), (0.75, 50, 0)]


def test_dividir_pares_y_impares():
    pares, impares = ch.dividir(["a", "b", "c", "d", "e"])
    assert pares == ["a", "c", "e"]
    assert impares == ["b", "d"]
