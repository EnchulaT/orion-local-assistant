import os

import numpy as np
import pytest

MODELO = "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11"
WAV = f"{MODELO}/test_wavs/es.wav"
pytestmark = pytest.mark.skipif(not os.path.exists(WAV), reason="falta el modelo de Nemotron")


@pytest.fixture(scope="module")
def stt():
    from audio.stt_nemotron import NemotronSTT
    return NemotronSTT(MODELO)


def test_transcribe_el_ejemplo_en_espanol(stt):
    texto = stt.transcribe(WAV)
    assert texto and "país" in texto.lower()


def test_streaming_por_frames_da_el_mismo_texto(stt):
    """Alimentar en frames de 512 (como el AudioBus) debe dar lo mismo que el archivo entero."""
    from audio.stt_nemotron import leer_wav_mono
    muestras, sr = leer_wav_mono(WAV)
    stream = stt.iniciar()
    for i in range(0, len(muestras), 512):
        stt.alimentar(stream, muestras[i:i + 512], sr)
    assert stt.terminar(stream, sr) == stt.transcribe(WAV)


def test_silencio_da_none(stt, tmp_path):
    import wave
    ruta = tmp_path / "silencio.wav"
    with wave.open(str(ruta), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(np.zeros(16000, np.int16).tobytes())
    assert stt.transcribe(ruta) is None


def test_transcriptor_en_vivo_da_lo_mismo_que_el_archivo(stt):
    from audio.stt_nemotron import TranscriptorEnVivo, leer_wav_mono
    muestras, sr = leer_wav_mono(WAV)
    t = TranscriptorEnVivo(stt, sr)
    for i in range(0, len(muestras), 512):
        t.alimentar(muestras[i:i + 512])
    assert t.terminar() == stt.transcribe(WAV)
