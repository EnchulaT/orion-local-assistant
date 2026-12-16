"""STT streaming con Nemotron 3.5 ASR Streaming 0.6B (int8) vía sherpa-onnx, en CPU.

Es un reconocedor *online*: puede recibir el audio mientras se graba (`iniciar` → `alimentar` →
`terminar`), de modo que al acabar de hablar solo queda por decodificar el último fragmento.
`transcribe(archivo)` tiene la misma interfaz que `WhisperSTT.transcribe` para poder
intercambiarlos. No usa prompt: `prompt_override` se ignora. `idioma` ("es", "en"…) se fija por
stream con `set_option("language", …)`; None = detección automática.
"""
import io
import queue
import threading
import wave
from pathlib import Path

import numpy as np

from core.timing import step_timer

FRECUENCIA = 16000
# Silencio que se añade al final para que el encoder vacíe el último fragmento.
COLA_SILENCIO_S = 0.8


def leer_wav_mono(filename):
    """Devuelve (muestras float32 en [-1, 1], frecuencia) del primer canal de un WAV int16."""
    with wave.open(io.BytesIO(filename) if isinstance(filename, bytes) else str(filename), "rb") as wf:
        sr = wf.getframerate()
        canales = wf.getnchannels()
        datos = np.frombuffer(wf.readframes(wf.getnframes()), np.int16)
    return datos.reshape(-1, canales)[:, 0].astype(np.float32) / 32768.0, sr


class NemotronSTT:
    def __init__(self, model_dir, num_threads=4, idioma=None, cola_s=None):
        self.idioma = idioma
        self.cola_s = COLA_SILENCIO_S if cola_s is None else float(cola_s)
        if not 0 <= self.cola_s <= 2:
            raise ValueError("El silencio final de Nemotron debe estar entre 0 y 2 segundos.")
        # Un solo hilo a la vez dentro del reconocedor: un transcriptor descartado puede seguir
        # decodificando mientras empieza el turno siguiente, y sherpa-onnx no garantiza que eso
        # sea seguro (hubo un segfault en la primera prueba en vivo, 2026-12-03).
        self._candado = threading.Lock()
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
        with self._candado:
            stream = self._reconocedor.create_stream()
        if self.idioma:
            stream.set_option("language", self.idioma)
        return stream

    def alimentar(self, stream, muestras, sr=FRECUENCIA):
        """Añade audio (float32 en [-1, 1]) y decodifica lo que ya esté listo."""
        with self._candado:
            stream.accept_waveform(sr, np.asarray(muestras, dtype=np.float32))
            while self._reconocedor.is_ready(stream):
                self._reconocedor.decode_stream(stream)

    def parcial(self, stream):
        """Texto reconocido hasta ahora (puede cambiar al final)."""
        with self._candado:
            return (self._reconocedor.get_result(stream) or "").strip()

    def terminar(self, stream, sr=FRECUENCIA):
        """Cierra el stream y devuelve el texto final ('' si no hubo nada)."""
        with self._candado:
            stream.accept_waveform(sr, np.zeros(int(sr * self.cola_s), np.float32))
            stream.input_finished()
            while self._reconocedor.is_ready(stream):
                self._reconocedor.decode_stream(stream)
        return self.parcial(stream)

    # --- Por archivo (misma interfaz que WhisperSTT) ---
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


class TranscriptorEnVivo:
    """Transcribe un turno mientras se graba, en un hilo propio.

    `alimentar(frame)` solo encola (no frena el bucle de grabación); el hilo va decodificando.
    Al acabar el turno, `terminar()` espera lo que falte y devuelve el texto (None si quedó vacío
    o falló). `descartar()` lo abandona sin esperar (turno sin voz, o confirmación con whisper).
    """

    def __init__(self, stt, sr=FRECUENCIA):
        self._stt = stt
        self._sr = sr
        self._stream = stt.iniciar()
        self._cola = queue.Queue()
        self._error = None
        self._descartado = False
        self._hilo = threading.Thread(target=self._trabajar, name="nemotron-en-vivo", daemon=True)
        self._hilo.start()

    def alimentar(self, frame):
        self._cola.put(np.asarray(frame, dtype=np.float32).reshape(-1))

    def _trabajar(self):
        while True:
            muestras = self._cola.get()
            if muestras is None:
                return
            if self._error is None and not self._descartado:
                try:
                    self._stt.alimentar(self._stream, muestras, self._sr)
                except Exception as e:
                    self._error = e

    def parcial(self):
        """Lo transcrito hasta ahora (puede ir un poco atrás del audio)."""
        return self._stt.parcial(self._stream)

    def terminar(self, timeout=10.0):
        self._cola.put(None)
        self._hilo.join(timeout)
        if self._hilo.is_alive():
            print("[STT] Nemotron en vivo no terminó a tiempo.", flush=True)
            return None
        if self._error is not None:
            print(f"[STT] Nemotron en vivo falló: {self._error}", flush=True)
            return None
        try:
            return self._stt.terminar(self._stream, self._sr) or None
        except Exception as e:
            print(f"[STT] Nemotron en vivo falló al cerrar: {e}", flush=True)
            return None

    def descartar(self):
        """Lo abandona: el hilo deja de decodificar lo que quede en la cola y termina."""
        self._descartado = True
        self._cola.put(None)
