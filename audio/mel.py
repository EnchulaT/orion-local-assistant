"""Log-mel de Whisper en numpy, para Smart Turn sin transformers ni torch.

Preparación de referencia (github.com/pipecat-ai/smart-turn, `inference.py` y `audio_utils.py`,
verificados el 2026-12-02):
- Entrada: audio mono a 16 kHz. `truncate_audio_to_last_n_seconds(audio, 8)`: conserva los
  últimos 8 s; si es más corto, rellena con ceros A LA IZQUIERDA.
- `WhisperFeatureExtractor(chunk_length=8)` con `do_normalize=True`: normaliza la forma de onda a
  media 0 y varianza 1 (`(x - mean) / sqrt(var + 1e-7)`) antes del espectrograma.
- Espectrograma: n_fft=400, hop=160, ventana Hann periódica, centrado con pad reflect de 200 a
  cada lado; |X|^2; filtros mel Slaney de 80 bandas (0–8000 Hz, norm slaney); log10 con suelo
  1e-10; se descarta el último frame; `max(x, max - 8)`; `(x + 4) / 4`.
- Salida del modelo ONNX: entrada `input_features` con forma `[1, 80, 800]`. La salida ya es una
  probabilidad (sigmoide dentro del grafo, según el comentario de la referencia); no se aplica
  sigmoide aquí.

Verificado contra `tests/fixtures/mel_referencia.npz` (generado con `scripts/generar_fixture_mel.py`).
"""
import functools

import numpy as np

SR = 16000
N_FFT = 400
HOP = 160
N_MELS = 80
N_SAMPLES_DEFECTO = 8 * SR  # 128000


def _hz_a_mel(hz):
    # Escala mel Slaney: lineal bajo 1000 Hz, logarítmica por encima.
    f_sp = 200.0 / 3
    min_log_hz = 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = np.log(6.4) / 27.0
    hz = np.asarray(hz, np.float64)
    return np.where(hz >= min_log_hz, min_log_mel + np.log(np.maximum(hz, 1e-10) / min_log_hz) / logstep,
                    hz / f_sp)


def _mel_a_hz(mel):
    f_sp = 200.0 / 3
    min_log_hz = 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = np.log(6.4) / 27.0
    mel = np.asarray(mel, np.float64)
    return np.where(mel >= min_log_mel, min_log_hz * np.exp(logstep * (mel - min_log_mel)), f_sp * mel)


@functools.lru_cache(maxsize=1)
def _filtros_mel():
    """Matriz (n_fft//2 + 1, N_MELS) de filtros triangulares Slaney, normalizados por área."""
    n_bins = N_FFT // 2 + 1
    puntos_mel = np.linspace(_hz_a_mel(0.0), _hz_a_mel(SR / 2), N_MELS + 2)
    frec_filtros = _mel_a_hz(puntos_mel)
    frec_fft = np.linspace(0.0, SR / 2, n_bins)
    diferencias = np.diff(frec_filtros)
    pendientes = frec_filtros[None, :] - frec_fft[:, None]
    bajada = -pendientes[:, :-2] / diferencias[:-1]
    subida = pendientes[:, 2:] / diferencias[1:]
    filtros = np.maximum(0.0, np.minimum(bajada, subida))
    enorm = 2.0 / (frec_filtros[2:N_MELS + 2] - frec_filtros[:N_MELS])
    return filtros * enorm[None, :]


@functools.lru_cache(maxsize=1)
def _ventana_hann():
    # Hann periódica, como window_function("hann") de transformers.
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)


def _preparar(audio, n_samples):
    """Igual que truncate_audio_to_last_n_seconds: últimos n_samples, relleno de ceros a la izquierda."""
    x = np.asarray(audio, np.float64).reshape(-1)
    if len(x) > n_samples:
        return x[-n_samples:]
    if len(x) < n_samples:
        return np.pad(x, (n_samples - len(x), 0), mode="constant", constant_values=0.0)
    return x


def whisper_log_mel(audio, n_samples=N_SAMPLES_DEFECTO):
    """Log-mel (80, n_samples // 160), float32, con la preparación de referencia de Smart Turn."""
    x = _preparar(audio, n_samples)
    x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)  # do_normalize=True

    x = np.pad(x, N_FFT // 2, mode="reflect")       # center=True
    n_frames = 1 + (len(x) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n_frames)[:, None]
    espectro = np.fft.rfft(x[idx] * _ventana_hann(), n=N_FFT, axis=1)
    potencia = np.abs(espectro) ** 2                # (frames, n_fft//2 + 1)

    mel = (potencia @ _filtros_mel()).T            # (80, frames)
    mel = mel[:, :-1]                               # descarta el último frame, como Whisper
    log_mel = np.log10(np.maximum(mel, 1e-10))
    log_mel = np.maximum(log_mel, log_mel.max() - 8.0)
    return ((log_mel + 4.0) / 4.0).astype(np.float32)
