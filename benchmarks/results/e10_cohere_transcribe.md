# E10 — Cohere Transcribe 2 Nano frente a Nemotron y Parakeet

Medido el 2026-12-17 sobre `benchmarks/corpus/corpus.csv` (200 tomas de la voz del usuario: 110 comandos, 30 pausas, 45 preguntas, 15 tv), CPU i5-12500H, 4 hilos, sin carga.

Artefacto: `CohereLabs/cohere-transcribe-2.0-nano` (oficial, Apache-2.0, 450 M de parámetros, 14 idiomas incl. español, `model.safetensors` de 912 147 414 bytes, SHA-256 `4b59b6ce…edc14` **coincide** con el publicado). Formato: Transformers ≥ 5.27 (`cohere_asr_v2`, sin código remoto), entrada audio 16 kHz mono (`processor.apply_transcription_request(audio, language="es")`). **No** es ONNX ni sherpa-onnx: necesita PyTorch + Transformers y Python ≥ 3.11, que NO están en el `venv` del proyecto; se probó en un entorno aparte (`venv` temporal con `torch` CPU y `transformers` 5.27.1) con el modelo cargado desde disco y red desactivada.

| motor | WER por frase | WER corpus | latencia tras el fin del audio (s) | cómputo medio (s) | RAM pico |
|---|---|---|---|---|---|
| **Cohere Transcribe 2 Nano** | 0,049 | **4,5 %** | ≈ 2,1–2,7 (no es streaming: transcribe al final) | 2,1–2,7 | 1,4 GB |
| Nemotron 560 ms (-es) | 0,076 | 6,97 % | **0,27** (transcribe mientras se habla) | 1,17 | (ya cargado) |
| Parakeet TDT 0.6B | 0,102 | 9,35 % | 0,39 | 0,39 | (ya cargado) |

Por tipo (WER de corpus): Cohere comando 5,2 % · pausa 8,4 % · pregunta 1,3 % · tv 3,4 %; Nemotron 7,3 · 9,6 · 6,0 · 1,7; Parakeet 9,4 · 9,0 · 9,3 · 10,2.

Lectura: Cohere es **más exacto** (WER relativo −35 % frente a Nemotron, sobre todo en preguntas largas) pero tarda ~2 s *después* de que termines de hablar, unas diez veces lo que Nemotron, y pide 1,4 GB y PyTorch. Errores que se le ven: «pon bad bunny» → «Combat Bunny», «abre spotify» → «Ahora Spotify» (los nombres propios siguen siendo el punto débil de todos). Cohere no tiene API de streaming en este artefacto; para usarlo habría que transcribirlo en una segunda pasada selectiva (C14), no como motor principal. El script de la prueba: `benchmarks/exploratorio/cohere_transcribe_nano.py`.
