"""STT streaming con Nemotron 3.5 ASR Streaming 0.6B (int8) vía sherpa-onnx, en CPU.

Es un reconocedor *online*: puede recibir el audio mientras se graba (`iniciar` → `alimentar` →
`terminar`), de modo que al acabar de hablar solo queda por decodificar el último fragmento.
`transcribe(archivo)` tiene la misma interfaz que `FastWhisperSTT.transcribe` para poder
intercambiarlos. No usa prompt: `prompt_override` se ignora. `idioma` ("es", "en"…) se fija por
stream con `set_option("language", …)`; None = detección automática.
"""
import wave
from pathlib import Path

import numpy as np

from core.timing import step_timer

FRECUENCIA = 16000
# Silencio que se añade al final para que el encoder vacíe el último fragmento.
COLA_SILENCIO_S = 0.8


def leer_wav_mono(filename):
    """Devuelve (muestras float32 en [-1, 1], frecuencia) del primer canal de un WAV int16."""
    with wave.open(str(filename), "rb") as wf:
        sr = wf.getframerate()
        canales = wf.getnchannels()
        datos = np.frombuffer(wf.readframes(wf.getnframes()), np.int16)
    return datos.reshape(-1, canales)[:, 0].astype(np.float32) / 32768.0, sr


class NemotronSTT:
    def __init__(self, model_dir, num_threads=4, idioma=None):
        self.idioma = idioma
        import sherpa_onnx
        d = Path(model_dir)
        self._reconocedor = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"),
            encoder=str(d / "encoder.int8.onnx"),
            decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"),
            num_threads=int(num_threads),
        )

    # --- Streaming ---
    def iniciar(self):
        """Crea un stream nuevo para un turno."""
        stream = self._reconocedor.create_stream()
        if self.idioma:
            stream.set_option("language", self.idioma)
        return stream

    def alimentar(self, stream, muestras, sr=FRECUENCIA):
        """Añade audio (float32 en [-1, 1]) y decodifica lo que ya esté listo."""
        stream.accept_waveform(sr, np.asarray(muestras, dtype=np.float32))
        while self._reconocedor.is_ready(stream):
            self._reconocedor.decode_stream(stream)

    def parcial(self, stream):
        """Texto reconocido hasta ahora (puede cambiar al final)."""
        return (self._reconocedor.get_result(stream) or "").strip()

    def terminar(self, stream, sr=FRECUENCIA):
        """Cierra el stream y devuelve el texto final ('' si no hubo nada)."""
        stream.accept_waveform(sr, np.zeros(int(sr * COLA_SILENCIO_S), np.float32))
        stream.input_finished()
        while self._reconocedor.is_ready(stream):
            self._reconocedor.decode_stream(stream)
        return self.parcial(stream)

    # --- Por archivo (misma interfaz que FastWhisperSTT) ---
    def transcribe(self, filename, prompt_override=None):
        """Transcribe un WAV mono int16. Devuelve el texto, o None si quedó vacío o falló."""
        try:
            with step_timer("Transcripción, Nemotron"):
                muestras, sr = leer_wav_mono(filename)
                stream = self.iniciar()
                self.alimentar(stream, muestras, sr)
                texto = self.terminar(stream, sr)
        except Exception as e:
            print(f"[STT] Nemotron falló: {e}", flush=True)
            return None
        return texto or None
