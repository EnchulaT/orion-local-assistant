import os
import time

import numpy as np
import pytest

from audio.turn import SmartTurn

MODELO = "models/smart-turn-v3.onnx"
pytestmark = pytest.mark.skipif(not os.path.exists(MODELO), reason="falta modelo")


def test_probabilidad_en_rango():
    st = SmartTurn(MODELO)
    p_cero = st.prob_completo(np.zeros(2 * 16000, np.float32))
    p_ruido = st.prob_completo((np.random.default_rng(0).standard_normal(10 * 16000) * 0.1).astype(np.float32))
    assert 0.0 <= p_cero <= 1.0 and 0.0 <= p_ruido <= 1.0


def test_latencia_con_8_segundos():
    st = SmartTurn(MODELO)
    audio = (np.random.default_rng(1).standard_normal(8 * 16000) * 0.1).astype(np.float32)
    st.prob_completo(audio)  # calentamiento
    # El mínimo (no la media) aguanta una CPU ocupada (por ejemplo, con BMO corriendo): basta una
    # llamada rápida para descartar un modelo equivocado, que nunca bajaría de 100 ms.
    tiempos_ms = []
    for _ in range(10):
        t0 = time.perf_counter()
        st.prob_completo(audio)
        tiempos_ms.append((time.perf_counter() - t0) * 1000)
    assert min(tiempos_ms) < 100, f"{min(tiempos_ms):.1f} ms en la llamada más rápida"
