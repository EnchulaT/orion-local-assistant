import os

import numpy as np
import pytest

from audio.mel import whisper_log_mel

FIXTURE = "tests/fixtures/mel_referencia.npz"
pytestmark = pytest.mark.skipif(not os.path.exists(FIXTURE), reason="falta fixture")


def test_coincide_con_referencia():
    ref = np.load(FIXTURE)
    for i in range(3):
        m = whisper_log_mel(ref[f"audio_{i}"])
        assert m.shape == ref[f"mel_{i}"].shape
        assert np.max(np.abs(m - ref[f"mel_{i}"])) < 1e-3, f"señal {i}"
