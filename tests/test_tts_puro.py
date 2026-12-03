import numpy as np

from audio.fast_tts import aplicar_ganancia


def test_ganancia_uno_devuelve_el_mismo_objeto():
    chunk = np.array([1000, -1000], np.int16)
    assert aplicar_ganancia(chunk, 1.0) is chunk


def test_ganancia_menor_atenua():
    assert aplicar_ganancia(np.array([1000, -1000], np.int16), 0.3).tolist() == [300, -300]


def test_ganancia_mayor_recorta():
    assert aplicar_ganancia(np.array([30000], np.int16), 2.0).tolist() == [32767]
