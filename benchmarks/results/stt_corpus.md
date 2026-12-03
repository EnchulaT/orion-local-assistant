# STT sobre el corpus: whisper frente a Parakeet

Whisper: `./whisper.cpp/models/ggml-large-v3-turbo.bin` (con el prompt de config.json). Parakeet: `models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8`.

| tipo | motor | n | WER medio | latencia media (s) |
|---|---|---|---|---|
| comando | whisper | 20 | 0.156 | 3.78 |
| comando | parakeet | 20 | 0.233 | 0.16 |
| pausa | whisper | 10 | 0.080 | 3.52 |
| pausa | parakeet | 10 | 0.100 | 0.27 |
| pregunta | whisper | 15 | 0.018 | 4.13 |
| pregunta | parakeet | 15 | 0.160 | 0.24 |
| tv | whisper | 5 | 0.000 | 3.41 |
| tv | parakeet | 5 | 0.100 | 0.18 |
| TOTAL | whisper | 50 | 0.084 | 3.80 |
| TOTAL | parakeet | 50 | 0.171 | 0.21 |
