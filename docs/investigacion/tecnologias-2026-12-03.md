# Tecnologías para actualizar BMO (2026-12-03)

**Fuente principal:** [`claude-research-2026-12-03.md`](claude-research-2026-12-03.md), el catálogo
hecho con Claude Research a partir de `PROMPT-claude-research.md`. Nada de lo que dice se ha
instalado ni probado en este repo; las cifras son de sus fuentes, no nuestras.

## Qué ya se midió aquí (para cruzarlo con el catálogo)

- **STT, corpus de 50 frases** (`benchmarks/results/stt_corpus.md`): whisper WER 0,084 a 3,8 s;
  Parakeet TDT v3 WER 0,171 a 0,21 s (dos frases vacías y comandos rotos). El catálogo propone
  **Nemotron 3.5 ASR Streaming** sobre el mismo sherpa-onnx: **hay que medirlo con el mismo corpus
  (`benchmark_stt_corpus.py`) antes de creerle**, sobre todo en comandos cortos, donde Parakeet falló.
- **LLM con Vulkan en Ollama** (`benchmarks/results/llm_vulkan.md`, `llm_cpu.md`): solo gana en frío
  (31,6 s frente a 62,2 s); con caché y en tok/s queda igual (8–9 tok/s con el prompt de 3274 tokens).
  El catálogo lo confirma: la palanca es el prefill y el tamaño del prompt.
- **Wake word y fin de turno:** ya hay cabeza propia (`models/wakeword_cabeza.npz`) y Smart Turn;
  el catálogo propone la cabeza conv‑attention de livekit‑wakeword v1 y voxturn‑personal (este
  último necesita PyTorch: choca con la regla 7).

## Piezas del inventario sin cubrir en el catálogo

Búsqueda web (solo SearXNG), cámara (OpenCV), arranque y empaquetado (systemd --user, uv).
