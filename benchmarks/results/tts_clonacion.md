# TTS: clonar la voz de BMO frente a Piper (2026-12-03)

Motores en el `llama.cpp` local (`llama-tts`), referencia: 8,4 s de BMO limpios (3 frases del
dataset, `models/tts/ref/bmo_ref_a.wav`; la B da peor). 4 frases de BMO. Muestras para oír en
`models/voces_prueba/tts_2026-12-03/` (no versionado).

- **WER**: la muestra transcrita con whisper (¿se entiende? ¿se corta?).
- **Parecido**: coseno WeSpeaker con la huella media de las frases aprobadas de BMO (como
  `voz_bmo/calidad.py`). Clips reales de BMO: 0,85–0,95.

| Motor | WER medio | Parecido a BMO | Velocidad (CPU i5-12500H) |
|---|---|---|---|
| Piper `es_MX-claude-high` (actual) | 0,02 | 0,66 | ~0,2 s por frase |
| Piper `bmo.onnx` (**BMO en inglés** del proyecto original, `en-us`) | 0,65 | 0,74 | ~0,2 s |
| Pocket TTS español (100 M, GGUF de EryriLabs), clonando con la ref. A | 0,15 | 0,59 | 4–6× tiempo real |
| Qwen3-TTS 1,7 B Q4_K_M, clonación con transcripción (ICL) | 0,00 | 0,72 | **0,46× tiempo real** (Vulkan igual) |

Lectura:
- Ningún clonado en cero disparos llega a sonar a BMO según la huella (≤ 0,71; claude-high ya da 0,66).
  Un personaje de caricatura con 8 s de referencia no alcanza.
- Pocket TTS: rápido, pero a veces se come el inicio de la frase o se cuelga (la duración varía mucho
  entre semillas; `llama.cpp` avisa que no tiene ajustes para la variante «spanish»).
- Qwen3-TTS: se entiende perfecto, pero a la mitad del tiempo real no sirve para hablar en vivo.
- Camino recomendado: seguir con **Piper afinado con la voz de BMO** (dataset de 17,4 min,
  reanudando desde el `last.ckpt` en español). Es el más rápido y el único que aprende el timbre.
  Falta medir el modelo de Kaggle (6,5 min) con estas mismas dos métricas.
