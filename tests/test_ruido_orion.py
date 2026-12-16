import numpy as np
import pytest

from benchmarks.ruido_orion import HZ, SEGUNDOS, config_con_aec, metricas, pista


def test_alinea_la_pista_y_distingue_un_corte_de_las_pausas():
    ref = pista()
    captura = np.r_[np.zeros(24000), ref.copy(), np.zeros(9600)]
    inicio = HZ // 2 + HZ * 2 + HZ // 4
    captura[inicio:inicio + HZ // 20] = 0
    resultado = metricas(captura, ref)
    assert resultado["cortes"] == 1
    assert resultado["cortes_por_min"] == 60 / SEGUNDOS
    assert resultado["rms_pausas"] == 0


def test_monitor_sin_senal():
    ref = pista()
    with pytest.raises(ValueError, match="tono"):
        metricas(np.zeros_like(ref), ref)


def test_sin_aec_solo_cambia_aec_en_una_copia():
    original = {"aec_enabled": True, "input_device": None, "output_device": None}
    apagada = config_con_aec(original, True)
    assert apagada == {"aec_enabled": False, "input_device": None, "output_device": None}
    assert original == {"aec_enabled": True, "input_device": None, "output_device": None}
    assert config_con_aec(original, False) == original
