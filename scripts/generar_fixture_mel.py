"""Genera tests/fixtures/mel_referencia.npz con la preparación de referencia de Smart Turn.

Usa transformers, que NO está en el venv del proyecto. Ejecutar con un venv temporal:

    <venv_temporal>/bin/python scripts/generar_fixture_mel.py

Referencia: github.com/pipecat-ai/smart-turn, inference.py y audio_utils.py (verificados el
2026-12-02): truncate_audio_to_last_n_seconds(audio, 8) (conserva los últimos 8 s; si es más
corto, rellena con ceros A LA IZQUIERDA) y WhisperFeatureExtractor(chunk_length=8) llamado con
padding="max_length", max_length=128000, truncation=True, do_normalize=True.
"""
import os

import numpy as np
from transformers import WhisperFeatureExtractor

SR = 16000
N_SAMPLES = 8 * SR
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def truncate_audio_to_last_n_seconds(audio, n_seconds=8, sample_rate=SR):
    max_samples = n_seconds * sample_rate
    if len(audio) > max_samples:
        return audio[-max_samples:]
    if len(audio) < max_samples:
        return np.pad(audio, (max_samples - len(audio), 0), mode="constant", constant_values=0)
    return audio


def senales():
    rng = np.random.default_rng(0)
    t8 = np.arange(8 * SR) / SR
    return [
        (rng.standard_normal(3 * SR) * 0.1).astype(np.float32),          # ruido 3 s (se rellena)
        (0.5 * np.sin(2 * np.pi * 440.0 * t8)).astype(np.float32),        # tono 440 Hz, 8 s
        (rng.standard_normal(10 * SR) * 0.1).astype(np.float32),         # ruido 10 s (se recorta)
    ]


def main():
    extractor = WhisperFeatureExtractor(chunk_length=8)
    datos = {}
    for i, audio in enumerate(senales()):
        preparado = truncate_audio_to_last_n_seconds(audio, n_seconds=8)
        salida = extractor(
            preparado,
            sampling_rate=SR,
            return_tensors="np",
            padding="max_length",
            max_length=N_SAMPLES,
            truncation=True,
            do_normalize=True,
        )
        mel = salida.input_features.squeeze(0).astype(np.float32)
        datos[f"audio_{i}"] = audio
        datos[f"mel_{i}"] = mel
        print(f"señal {i}: entrada {audio.shape} -> mel {mel.shape}, "
              f"min {mel.min():.3f} max {mel.max():.3f}")
    ruta = os.path.join(RAIZ, "tests", "fixtures", "mel_referencia.npz")
    np.savez_compressed(ruta, **datos)
    print("guardado:", os.path.normpath(ruta))


if __name__ == "__main__":
    main()
