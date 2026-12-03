"""STT con Parakeet TDT 0.6B v3 (int8) vía sherpa-onnx, en CPU.

Misma interfaz que `FastWhisperSTT.transcribe` para poder intercambiarlos. No usa prompt: el
`prompt_override` de los turnos de confirmación se ignora (esos turnos siguen yendo a whisper).
"""
import wave
from pathlib import Path

import numpy as np

from core.timing import step_timer


class ParakeetSTT:
    def __init__(self, model_dir, num_threads=4):
        import sherpa_onnx
        d = Path(model_dir)
        self._reconocedor = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder.int8.onnx"),
            decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"),
            tokens=str(d / "tokens.txt"),
            num_threads=int(num_threads),
            model_type="nemo_transducer",
        )

    def transcribe(self, filename, prompt_override=None):
        """Transcribe un WAV mono int16. Devuelve el texto, o None si quedó vacío o falló."""
        try:
            with step_timer("Transcripción, Parakeet"):
                with wave.open(str(filename), "rb") as wf:
                    sr = wf.getframerate()
                    canales = wf.getnchannels()
                    datos = np.frombuffer(wf.readframes(wf.getnframes()), np.int16)
                muestras = datos.reshape(-1, canales)[:, 0].astype(np.float32) / 32768.0
                stream = self._reconocedor.create_stream()
                stream.accept_waveform(sr, muestras)
                self._reconocedor.decode_stream(stream)
                texto = (stream.result.text or "").strip()
        except Exception as e:
            print(f"[STT] Parakeet falló: {e}", flush=True)
            return None
        return texto or None
