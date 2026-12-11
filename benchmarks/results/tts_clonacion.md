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

## Piper afinado en Kaggle, versión 5 (2026-12-04)

Reanudado desde la época 1000 (`bmo-antes`, salida de la versión 2) con el dataset de 17,4 min; el
límite de tiempo de Kaggle lo cortó en la época ~1880. Muestras en
`models/voces_prueba/kaggle_v5_2026-12-04/` (no versionado). Síntesis con `piper-tts` (el binario
1.2.0 de `piper/` aborta con estos modelos: fonemas de varios caracteres). ~0,55 s para 13 s de audio.

| Voz | WER medio | Parecido a BMO |
|---|---|---|
| `bmo-antes` (época 1000) | 0,06 | 0,835 |
| `bmo-ep1373-mos1.484` | 0,08 | 0,816 |
| `bmo-ep1731-mos1.548` (mejor `val_mos`) | 0,10 | 0,830 |
| `bmo-ep1763-mos1.485` | 0,25 | **0,840** |
| `bmo-ep1877-mel0.454` (mejor `val_mel` = la última) | 0,06 | 0,823 |
| `es_MX-claude-high` (actual) | 0,02 | 0,659 |

Lectura: todas las de BMO quedan a ras de los clips reales (0,85–0,95), muy por encima de cualquier
clonado. Las 880 épocas extra no mejoran las métricas frente a `bmo-antes`: el modelo ya había
convergido. El WER de 0,08 de la frase 2 lo tienen todas («9» en vez de «nueve»: es la métrica, no la
voz). La frase 3 («Encontré esto…») sale mal en todas las de BMO. `ep1763` es la más parecida, pero
la que peor se entiende.

## Clonadores para datos sintéticos: Qwen3-TTS frente a Fish S2 Pro (2026-12-04)

Las 9 frases de `benchmarks/tts_frases_bmo.txt`. Muestras en `models/voces_prueba/ep1877_2026-12-04/`.
Referencias: `ref_ep1877.wav` (10 s generados por Piper `ep1877`) y `ref_real_25s.wav` (27 s de 9 clips
reales del dataset, de varios episodios). Fish S2 Pro: `ggml-org/s2-pro-GGUF` Q8_0 + mmproj BF16 (6,3 GB, licencia
de investigación de Fish Audio), en CPU (en Vulkan del iGPU va igual o más lento).

| Voz | WER medio | Parecido a BMO | Tiempo de las 9 frases |
|---|---|---|---|
| Piper `ep1877` (`length_scale` 1,15) | 0,24 | **0,790** | ~1 s |
| Fish S2 Pro + ref `ep1877` | 0,09 | **0,766** | ~6 min |
| Qwen3 1,7 B Q4 + ref `ep1877` | 0,08 | 0,757 | ~1,5 min |
| Fish S2 Pro + ref real 27 s | 0,10 | 0,689 | ~10 min |
| Qwen3 1,7 B Q4 + ref real 27 s | 0,08 | 0,582 | ~1,7 min |

Los WER de 0,08–0,10 son casi todos de la métrica (cifras en vez de palabras); Fish S2 Pro se come el
«¡Uy!». La referencia real **empeora** el parecido en los dos: mezcla episodios, niveles y ruidos, y el
clonador copia también eso. La de `ep1877` es uniforme. Con ella, Fish S2 Pro clona un poco mejor que
Qwen3, pero tarda unas 4 veces más (unas 10 veces el tiempo real).
