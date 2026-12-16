"""Phonon como motor de voz (sin el paquete ptts real ni modelos)."""
import sys
import types

import numpy as np

from audio import fast_tts, tts_phonon

CONFIG = {"tts_motor": "phonon", "phonon_modelo": "hf://x/y", "phonon_quant": "q8",
          "phonon_voz": "voz.safetensors", "phonon_hilos": 0, "voice_model": "piper/no-existe.onnx"}


class _TTSFalso:
    sample_rate = 24000

    def __init__(self, modelo, quant=None, lang=None):
        self.voces = {}

    def add_voice(self, nombre, ruta):
        self.voces[nombre] = ruta

    def synth(self, texto, voice=None):
        assert voice == tts_phonon.VOZ
        return np.array([0.0, 0.5, -2.0], dtype=np.float32)


def test_phonon_da_int16_a_su_tasa(monkeypatch):
    monkeypatch.setitem(sys.modules, "ptts", types.SimpleNamespace(TTS=_TTSFalso))
    tts_phonon.descargar()
    audio, tasa = tts_phonon.sintetizar(CONFIG, "hola")
    assert tasa == 24000 and audio.dtype == np.int16
    assert list(audio) == [0, 16383, -32767]       # recortado a [-1, 1]


def test_si_phonon_falla_sigue_piper(monkeypatch):
    monkeypatch.setattr(fast_tts, "_PHONON_ROTO", False)

    def roto(config, texto):
        raise OSError("modelo restringido")
    monkeypatch.setattr(tts_phonon, "sintetizar", roto)
    piper = []
    monkeypatch.setattr(fast_tts, "_synthesize_persistent", lambda *a: piper.append(a) or (np.zeros(3, np.int16), 22050))
    assert fast_tts._sintetizar(CONFIG, "hola")[1] == 22050
    assert fast_tts._PHONON_ROTO
    fast_tts._sintetizar(CONFIG, "otra")            # ya no reintenta Phonon
    assert len(piper) == 2


class _StreamFalso:
    def __init__(self, n):
        self.n, self.cerrado = n, False

    def __iter__(self):
        return self

    def __next__(self):
        if self.cerrado or self.n == 0:
            raise StopIteration
        self.n -= 1
        return np.full(4, 0.5, np.float32)

    def close(self):
        self.cerrado = True


def test_stream_de_phonon_da_pedazos_y_silencio_final(monkeypatch):
    fuente = _StreamFalso(3)
    monkeypatch.setattr(fast_tts, "_PHONON_ROTO", False)
    monkeypatch.setattr(tts_phonon, "_cargar", lambda config: types.SimpleNamespace(
        sample_rate=24000, stream=lambda texto, voice=None: fuente))
    monkeypatch.setattr(fast_tts, "_get_output_rate_for", lambda rate, device=None: (rate, False))
    pedazos, tasa = fast_tts._stream_phonon(CONFIG, "hola")
    lista = list(pedazos)
    assert tasa == 24000 and len(lista) == 4               # 3 pedazos + el silencio final
    assert lista[0].dtype == np.int16 and lista[0][0] == 16383
    assert len(lista[-1]) == 24000 * fast_tts.SILENCIO_FINAL_MS // 1000 and not lista[-1].any()


def test_cerrar_antes_de_leer_corta_phonon(monkeypatch):
    fuente = _StreamFalso(100)
    monkeypatch.setattr(fast_tts, "_PHONON_ROTO", False)
    monkeypatch.setattr(tts_phonon, "_cargar", lambda config: types.SimpleNamespace(
        sample_rate=24000, stream=lambda texto, voice=None: fuente))
    monkeypatch.setattr(fast_tts, "_get_output_rate_for", lambda rate, device=None: (rate, False))
    pedazos, _ = fast_tts._stream_phonon(CONFIG, "hola")
    pedazos.close()
    assert fuente.cerrado


def test_con_piper_no_hay_streaming():
    assert fast_tts._stream_phonon({**CONFIG, "tts_motor": "piper"}, "hola") is None


def test_la_limpieza_conserva_tildes_y_signos_de_apertura():
    assert fast_tts.normalize_for_speech("¿Qué tal, señor? ¡Está a 23°C!") == "¿Qué tal, señor? ¡Está a 23 grados!"
