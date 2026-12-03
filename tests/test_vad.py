import glob
import os
import wave

import numpy as np
import pytest
import scipy.signal

from audio.vad import SileroVAD

MODELO = "models/silero_vad.onnx"
pytestmark = pytest.mark.skipif(not os.path.exists(MODELO), reason="falta modelo")


def cargar_voz_16k():
    ruta = sorted(glob.glob("sounds/greeting_sounds/*.wav"))[0]
    with wave.open(ruta) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), np.int16).reshape(-1, ch)[:, 0].astype(np.float32) / 32768
    return scipy.signal.resample_poly(x, 16000, sr).astype(np.float32)


def test_silencio_baja_probabilidad():
    v = SileroVAD(MODELO)
    assert max(v.prob(np.zeros(512, np.float32)) for _ in range(20)) < 0.2


def test_voz_alta_probabilidad():
    v = SileroVAD(MODELO)
    x = cargar_voz_16k()
    probs = [v.prob(x[i:i + 512]) for i in range(0, len(x) - 512, 512)]
    assert max(probs) > 0.5


def test_reset_restablece_el_estado():
    v = SileroVAD(MODELO)
    x = cargar_voz_16k()
    primera = [v.prob(x[i:i + 512]) for i in range(0, 512 * 5, 512)]
    v.reset()
    segunda = [v.prob(x[i:i + 512]) for i in range(0, 512 * 5, 512)]
    assert np.allclose(primera, segunda, atol=1e-6)
