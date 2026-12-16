import numpy as np

from audio import ding_dong


def _frecuencia_dominante(trozo, sr):
    espectro = np.abs(np.fft.rfft(trozo.astype(np.float64) * np.hanning(len(trozo))))
    return np.fft.rfftfreq(len(trozo), 1 / sr)[np.argmax(espectro)]


def test_ding_dong_es_int16_sin_saturar():
    audio = ding_dong.generar()
    assert audio.dtype == np.int16
    assert 1.2 < len(audio) / ding_dong.SR < 1.8
    assert 0.4 * 32767 < np.max(np.abs(audio)) < 0.5 * 32767
    assert abs(int(audio[0])) < 500 and abs(int(audio[-1])) < 500   # sin clic al empezar ni al terminar


def test_primero_suena_el_ding_y_despues_el_dong():
    sr = ding_dong.SR
    audio = ding_dong.generar()
    ding = _frecuencia_dominante(audio[int(0.05 * sr):int(0.35 * sr)], sr)
    dong = _frecuencia_dominante(audio[int(0.75 * sr):int(1.05 * sr)], sr)
    assert abs(ding - ding_dong.NOTA_DING) < 10
    assert abs(dong - ding_dong.NOTA_DONG) < 10
