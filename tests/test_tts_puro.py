import numpy as np

from audio.fast_tts import aplicar_ganancia


def test_ganancia_uno_devuelve_el_mismo_objeto():
    chunk = np.array([1000, -1000], np.int16)
    assert aplicar_ganancia(chunk, 1.0) is chunk


def test_ganancia_menor_atenua():
    assert aplicar_ganancia(np.array([1000, -1000], np.int16), 0.3).tolist() == [300, -300]


def test_ganancia_mayor_recorta():
    assert aplicar_ganancia(np.array([30000], np.int16), 2.0).tolist() == [32767]


def test_precalentar_cache_guarda_todas(monkeypatch):
    import audio.fast_tts as fast_tts
    from audio.frases_cache import FRASES_CACHE
    monkeypatch.setattr(fast_tts, "_synthesize_persistent", lambda *a, **k: (np.ones(10, np.int16), 22050))
    monkeypatch.setattr(fast_tts, "_AUDIO_CACHE", {})
    assert fast_tts.precalentar_cache({"voice_model": "x.onnx"}) == len(FRASES_CACHE)


def test_clave_cache_ignora_espacios_y_mayusculas():
    from audio.fast_tts import clave_cache
    assert clave_cache("  Listo. ") == clave_cache("listo.")


def test_libreria_piper_lee_voces_nuevas():
    """Las voces medium en español piden Piper >= 1.5; el binario 1.2.0 de piper/ no las lee."""
    import os
    import pytest
    from audio import fast_tts
    voz = "piper/es_ES-sharvard-medium.onnx"
    if fast_tts._PiperVoice is None or not os.path.exists(voz):
        pytest.skip("falta piper-tts o la voz")
    audio, sr = fast_tts._synthesize_persistent(voz, "Hola.", 1)
    assert sr == 22050 and len(audio) > 1000 and audio.dtype == np.int16
