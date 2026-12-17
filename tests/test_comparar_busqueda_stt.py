import os

import pytest

from benchmarks import comparar_busqueda_stt as cb


def test_c08_tres_configuraciones_con_los_caminos_pedidos():
    assert cb.CONFIGURACIONES == {"voraz": ("greedy_search", 1), "beam2": ("modified_beam_search", 2),
                                  "beam4": ("modified_beam_search", 4)}


def test_c08_percentil_toma_valores_de_la_lista():
    v = [0.1, 0.2, 0.3, 0.4, 1.0]
    assert cb.percentil(v, 0.95) == 1.0 and cb.percentil(v, 0.0) == 0.1 and cb.percentil([0.5], 0.95) == 0.5


@pytest.mark.skipif(not (cb.MODELO / "tokens.txt").exists() or not os.path.exists("benchmarks/corpus/001_comando.wav"),
                    reason="falta el modelo o el corpus")
def test_c08_el_mismo_audio_da_el_mismo_texto_en_dos_corridas():
    from audio.stt_nemotron import leer_wav_mono
    m, sr = leer_wav_mono("benchmarks/corpus/001_comando.wav")
    rec = cb.crear("modified_beam_search", 2)
    assert cb.transcribir(rec, m, sr)[0] == cb.transcribir(rec, m, sr)[0]
