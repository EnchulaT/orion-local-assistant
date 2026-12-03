import numpy as np

from voz_bmo.extraer_bmo import minutos_por_umbral, similitud_frase

SR = 16000


def test_minutos_por_umbral():
    r = minutos_por_umbral([(0.9, 60.0), (0.7, 30.0), (0.5, 120.0)], (0.6, 0.8))
    assert r == {0.6: (2, 1.5), 0.8: (1, 1.0)}


def test_frase_larga_con_otro_hablante_cae_por_la_mitad_peor():
    bmo, otro = np.array([1.0, 0.0]), np.array([0.0, 1.0])
    # Huella falsa: la primera mitad «suena» a BMO (valores positivos), la segunda a otro.
    huella = lambda a: (bmo if a.mean() > 0 else otro) if abs(a.mean()) > 0.4 else (bmo + otro) / np.sqrt(2)
    audio = np.concatenate([np.full(2 * SR, 0.5), np.full(2 * SR, -0.5)])
    assert similitud_frase(audio, huella, bmo) == 0.0
    corta = np.full(2 * SR, 0.5)                    # < 3 s: no se parte
    assert similitud_frase(corta, huella, bmo) == 1.0
