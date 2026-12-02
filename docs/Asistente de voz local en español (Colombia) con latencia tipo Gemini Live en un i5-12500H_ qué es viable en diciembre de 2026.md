# Asistente de voz local en español (Colombia) con latencia tipo Gemini Live en un i5-12500H: qué es viable en diciembre de 2026

En tu hardware no hay hoy ningún modelo de voz end-to-end o full-duplex que cumpla a la vez con español, tool calling confiable y ejecución en CPU/iGPU Intel. El camino viable es un pipeline encadenado en streaming: AEC de PipeWire, VAD neuronal con detector de turno semántico, STT en streaming en español, LLM pequeño con prompt cacheado y arranque especulativo, y TTS en CPU que arranque por cláusula. Con ese pipeline, los comandos frecuentes pueden responder en ~350–500 ms. Las respuestas conversacionales quedan en ~750–950 ms, en el límite de tu objetivo de 800 ms, y el decode del LLM es el cuello de botella.

## TL;DR

- **End-to-end/full-duplex: no son viables hoy en tu equipo.** Moshi, PersonaPlex, Sesame CSM y NemotronLabs VoiceChat son solo en inglés o requieren GPU NVIDIA. Qwen2.5/3-Omni en llama.cpp solo aceptan audio de entrada (sin salida de voz). LFM2.5-Audio corre en CPU pero solo habla inglés. El único candidato a vigilar es LFM3-Audio-2B (octubre de 2026): español y tool calling *afirmados por el autor*, sin mediciones independientes en CPU.
- **Cambios con mayor impacto sobre tu pipeline actual:**
  1. Reemplazar el silencio por energía de 0,7 s por Silero/TEN VAD (~250 ms) + Smart Turn v3.2 (~20–40 ms en CPU).
  2. Reemplazar whisper large-v3-turbo "al final" por STT en streaming en español: Moonshine Small Streaming ES y/o Parakeet TDT 0.6B v3 en sherpa-onnx.
  3. Cachear el prompt de sistema y las herramientas en el LLM y arrancarlo con la transcripción parcial.
  4. Enviar el texto a Piper por cláusula, no por oración.
  5. Activar `module-echo-cancel` de PipeWire para el barge-in por voz.
- **Mantén granite4.1:3b (o un modelo equivalente de 3–4B) para las herramientas y los atajos regex para los comandos.** Granite 4.1 3B tiene BFCL v3 60,8 (*afirmado por IBM*) y BFCL v4 live 76,5 % (*verificado* en un paper independiente). En los comandos destructivos, la confirmación tiene que ser determinista y no depender del modelo.

## Convenciones de este informe

- **[V] Verificado:** benchmark independiente, issue o PR de GitHub con mediciones, o reporte de usuarios.
- **[A] Afirmado por el autor:** README, model card, paper o blog del propio proyecto.
- **[S/D]:** sin datos para español o para CPU/iGPU Intel.

Muchas fuentes de 2026 son preprints recientes o repos pequeños. Por eso las trato como indicios, no como verdad establecida.

---

## 1. Modelos de voz end-to-end / full-duplex

### Tabla comparativa

| Modelo | Español (entrada/salida) | Tool calling | CPU / iGPU Intel | Latencia medida | Licencia | Madurez |
|---|---|---|---|---|---|---|
| **Kyutai Moshi** (2024) | No, solo inglés [A]\[1\] | No. Kyutai admite que Moshi "doesn't yet match… function-calling" [A]\[2\] | Sin ruta GGUF/ONNX/CPU con salida de voz. Requiere GPU, MLX o Rust/Candle [S/D CPU] | 160 ms teóricos y "200ms in practice" según el paper de Kyutai (arXiv 2410.00037), en GPU [A] | Código MIT/Apache, pesos CC-BY 4.0\[3\] | Estable pero congelado. Kyutai pivotó a Unmute |
| **NVIDIA PersonaPlex-7B** | No: "English speech response for English speech input" [A]\[4\] | No [A, tabla de NVIDIA]\[5\] | Solo GPU (≥24 GB) [S/D CPU]\[6\] | Solo GPU | NVIDIA Open Model License\[4\] | Investigación |
| **Sesame CSM-1B** | No, solo inglés. Es TTS, no speech-to-speech [A]\[7\]\[8\] | No (necesita un LLM aparte)\[9\] | Existe GGUF en ggml-org, pero solo como vocoder en ejemplos TTS [V parcial]\[10\] | S/D | Apache-2.0 | Demo/experimental |
| **GLM-4-Voice** | Chino/inglés (no verificado en esta investigación) | S/D | S/D | S/D | Licencia GLM-4 (no verificado) | Investigación 2024 |
| **Mini-Omni / Mini-Omni2** | Inglés (no verificado) | S/D | S/D | S/D | MIT (no verificado) | Prototipo académico |
| **LLaMA-Omni / LLaMA-Omni2** | Salida en inglés/chino (no verificado) | S/D | S/D | S/D | Términos de investigación (no verificado) | Prototipo académico |
| **Qwen2.5-Omni 3B/7B** | Entrada multilingüe. Salida de voz en español no verificada | No nativo de forma fiable | llama.cpp: solo "input audio+vision, **no audio output**" (PR #13784) [V]. Un usuario reporta que el 3B "does not perform very well on audio" [V]. El issue #31796 documenta que los clips se rellenan a 30 s (750 tokens de audio) [V]\[11\]\[12\]\[13\] | Sin cifras en CPU | Apache-2.0 / Qwen | Experimental en llama.cpp |
| **Qwen3-Omni 30B-A3B** | **Sí:** "speech understanding in 19 languages and speech generation in 10 languages", incluido el español (Qwen3-Omni Technical Report, arXiv 2509.17765) [A] | No verificado | llama.cpp solo soporta el "thinker" (audio→texto) [V]. La salida de audio en mtmd sigue en planificación (issue #21956)\[14\]\[15\] | "theoretical end-to-end first-packet latency of 234 ms" en GPU (arXiv 2509.17765) [A]. Sin cifras en CPU | Apache-2.0 (confirmado en arXiv 2509.17765) | Maduro en GPU, no en CPU |
| **Ultravox v0.5/v0.6** | Entrada sí (multilingüe). **Salida solo texto** [A]\[16\]\[17\] | Lo aporta el LLM base, no es nativo | Entrada de audio en llama.cpp funciona (ggml-org GGUF) [V]. El 1B tiene calidad limitada; ggml-org recomienda el 8B\[18\]\[19\] | S/D en CPU | MIT + licencia del backbone\[20\] | Estable como "oído" para un LLM |
| **LFM2.5-Audio-1.5B** (Liquid AI) | **No:** "Supported languages: English" [A]\[21\] | No nativo | **Sí: GGUF para llama.cpp con salida de voz en CPU** [A]. Hay reportes de usuarios funcionando en CPU [V, cualitativo]\[22\]\[23\] | Sin latencia de primer audio medida en CPU | LFM Open License v1.0\[24\] (con tope de ingresos)\[21\]\[25\] | Marcado como deprecado en favor de LFM3\[26\] |
| **LFM3-Audio-2B** (27-oct-2026) | ASR/TTS en 18 idiomas incluido el español [A]. Una fuente secundaria dice que el *voice chat* figura como solo inglés: **sin confirmar**\[27\]\[28\] | "supporting multilingual speech and tool calling" [A]\[27\] | Builds llama.cpp/ONNX según fuentes secundarias. Un PR de llamadart lo prueba como ASR en vivo en CPU macOS [V, solo ASR]\[29\]\[30\] | S/D de primer audio en CPU | LFM Open License v1.0 | Muy nuevo, sin evaluación independiente |
| **NemotronLabs VoiceChat 11B** (sep-2026) | No declarado. Encoder en inglés [A]\[5\]\[31\] | **Sí, nativo:** 82,5 % de F1 en selección de herramientas (FDB 3.0). "argument accuracy and end-to-end tool execution remain areas for improvement" [A]\[32\] | Solo vLLM en A100/H100/B200/RTX-6000 [A]\[5\] | 448 ms de turn-taking en GPU [A]\[5\] | OpenMDW 1.1, "research purposes only"\[5\] | Investigación |
| **DuplexSLA** (2026) | S/D | Sí, en un canal de acción paralelo [A]\[33\] | S/D | S/D | S/D | Paper + repo de investigación |
| **MiniCPM-o vía llama.cpp-omni** | S/D para español | S/D | Backbone de 8B (Qwen3-8B)\[34\] | TTFT <550 ms en RTX 4090, <650 ms en M4 Max [A]\[34\] | S/D | Fork experimental |

### Conclusión de la sección 1

**Hoy ninguno es viable en este hardware con tus requisitos.**

- Los que tienen full-duplex real (Moshi, PersonaPlex, NemotronLabs VoiceChat) son solo en inglés y necesitan GPU NVIDIA.
- Los que corren en llama.cpp en CPU (Qwen-Omni, Ultravox) solo hacen audio→texto. En la práctica son un STT+LLM fusionado y pierdes el control fino del STT. Además, el issue de padding a 30 s de Qwen2.5-Omni penaliza la latencia en CPU.\[13\]
- El único que reúne CPU + salida de voz + (según el autor) español y tool calling es **LFM3-Audio-2B**. Tiene semanas de vida, no tiene benchmarks independientes y su soporte de *conversación* en español está en duda.\[28\]

El propio Kyutai explica por qué construyó Unmute (pipeline encadenado) en vez de seguir con Moshi: los modelos de texto aportan "function-calling, stronger reasoning capabilities, and in-context learning".\[2\] El trabajo académico de 2026 sobre tool calling en modelos full-duplex usa arquitecturas *frontend-backend* que delegan las herramientas a un LLM de texto (arXiv 2609.19334).\[35\] Es la misma separación que ya tienes.

**Recomendación:** dedica como mucho un fin de semana a probar LFM3-Audio-2B en GGUF. Hazlo como experimento, no como base del producto.

---

## 2. Pipelines encadenados en streaming: proyectos de referencia

| Proyecto | Qué aporta | Técnicas de latencia | Español | ¿Sirve en tu hardware? |
|---|---|---|---|---|
| **Kyutai Unmute** | Envuelve cualquier LLM de texto con STT y TTS de Kyutai\[36\] | STT con retardo de 6 tokens (~0,5 s) y "semantic VAD". TTS que empieza con los primeros tokens de texto. TTS ~450 ms en GPUs separadas frente a ~750 ms en una sola L40S [A]\[2\]\[36\]\[37\] | **No:** STT 1B y TTS 1.6B solo en/fr [A]\[37\] | No (CUDA, ~16 GB de VRAM). Úsalo como referencia de diseño\[37\] |
| **Pipecat** (Daily) | Framework de pipelines de voz | Smart Turn v3.2 (detector de turno por audio, 23 idiomas). Estrategias de interrupción. Servicio Moonshine local con español [A]\[38\] | Sí (Smart Turn y Moonshine) | Sí, todo en CPU\[39\] |
| **LiveKit Agents** | Framework con turn detector propio | Detector de turno multilingüe por texto (Qwen2.5) y, en 2026, uno multimodal por audio (v1.0, 14 idiomas) [A]\[40\]\[41\] | Sí, el español está soportado\[40\] | Sí, en CPU (<500 MB de RAM)\[42\] |
| **huggingface/speech-to-speech** | Pipeline local de referencia | Barge-in por VAD con un mínimo de 384 ms de voz continua. Script de AEC con `module-echo-cancel` de PipeWire (PR #668) [V] | Depende de los modelos | Sí\[43\] |
| **Sonia assistant** | Asistente full-duplex sin GPU dedicada (<15 GB de RAM) | Barge-in que pausa, reanuda o cancela. AEC de PipeWire. Distingue backchannels del eco propio [A] | "Multilingual" [A] | Sí, es muy cercano a tu caso\[44\] |
| **RealtimeSTT / RealtimeTTS** | Librerías Python de STT/TTS en tiempo real | Transcripción con modelo "preview" + VAD, y TTS en streaming (descripción general, no verificada en esta investigación) | Depende del backend | Sí, pero no recogí mediciones |
| **Home Assistant Assist / Wyoming** | Protocolo de eventos sobre TCP para wake word, STT y TTS | No recogí datos de 2025-2026 en esta investigación [S/D] | Sí (Piper, Whisper) | Sí, pero no es un objetivo de baja latencia conversacional |

**Técnicas comunes que puedes copiar:**

1. **Todo en streaming:** STT incremental, LLM token a token y TTS que arranca con el primer fragmento de texto.
2. **Detección de turno semántica en vez de un silencio fijo largo.** Smart Turn corre "mientras el STT todavía finaliza la transcripción". En el análisis de Evalgent, el turno se libera a ~350 ms frente a ~800 ms con un timer de 0,6 s [V, análisis de terceros con supuestos].\[45\]
3. **Procesos persistentes con modelos precargados.** Ya lo haces.
4. **Cancelación inmediata de LLM y TTS al detectar barge-in**, vaciando el buffer de reproducción. El repo voice-assistant de armoryworks envía `{"type":"interrupt"}` y descarta el buffer [A].\[46\]
5. **Separar recursos.** Unmute baja la latencia del TTS repartiendo los servicios en GPUs distintas.\[36\] En tu caso, lo equivalente es fijar hilos y núcleos por servicio para evitar contención.

---

## 3. STT en streaming/incremental en español en CPU/iGPU

| Motor / modelo | Streaming real | Precisión en español | Velocidad en CPU | Licencia | Notas |
|---|---|---|---|---|---|
| **whisper.cpp large-v3-turbo** (tu actual, Vulkan) | No nativo. El modo "stream" re-decodifica ventanas | Alta en general. En un benchmark ibérico, whisper-large-v3 dio un WER macro de 19,34 % (incluye euskera y gallego) [V]\[47\] | **S/D para Iris Xe.** Hoy transcribes el clip completo al final, así que toda su latencia cae en la ruta crítica | MIT | Mantenlo como referencia de precisión |
| **Parakeet TDT 0.6B v3** (sherpa-onnx int8 / onnx-asr) | Offline por segmento (muy rápido). Variantes chunked | FLEURS es: 3,45 % según la model card oficial de NVIDIA (MLS 4,39 %, CoVoST 3,41 %) [A]; 3,12 % en la comparativa de moondream, que da 3,99 % con ruido a 10 dB y 5,44 % a 0 dB [V]. sherpa int8 sobre 30 frases: 3,07 % [V]. **Frases cortas: 24,44 % de WER** y 0,37 % de deriva a otro idioma (parakeet-es) [V] | RTF ~0,054 (18x tiempo real) en español int8 [V, repo de terceros]. 42x en x86 con sherpa-onnx int8 [V]. ~29,7x en i7-12700KF [A]\[48\]\[49\] | CC-BY-4.0\[50\] | La mejor relación precisión/velocidad en CPU. **Cuidado con los comandos cortos:** usa hotwords o decodificación bloqueada a español\[51\] |
| **Moonshine v2 Streaming ES** (Small 123M / Tiny 34M) | **Sí, nativo** | 4,9 % (Small) y 6,2 % (Tiny) según Moonshine [A]. Un tercero midió Small en 8,53 % limpio y **10,45 % con ruido** (Tiny: 12,15 % con ruido) [V]. Evaluado en FLEURS + MLS (español europeo). **Sin medición en habla espontánea latinoamericana** [A]\[52\]\[53\]\[54\] | Diseñado para CPU. Integrado en sherpa-onnx y Pipecat [A]\[38\]\[55\] | MIT (streaming). Los modelos antiguos no-streaming tienen licencia Community no comercial\[54\] | Lo mejor para tener parciales mientras hablas |
| **Voxtral Mini 4B Realtime** (Mistral, feb-2026) | Sí, retardo configurable entre 80 ms y 2,4 s\[56\] | WER promedio FLEURS de 8,72 % con 480 ms de retardo y 6,73 % con 2,4 s [fuente secundaria]\[56\] | 4B parámetros: pesado para tu CPU. El soporte de streaming en llama.cpp entró en b11675 (oct-2026) [V]\[57\] | Apache-2.0 | Prometedor, pero probablemente demasiado caro para hacerlo en paralelo con el LLM |
| **Nemotron 3.5 ASR Streaming 0.6B** | Sí | Cubre español [fuente secundaria]\[58\] | NeMo-Speech.cpp con GGUF en CPU. "only tested on Linux with NVIDIA" [V]\[59\] | OpenMDW-1.1\[59\] | Inmaduro en CPU |
| **Kyutai STT** | Sí | **No: solo en/fr** [A]\[60\] | — | CC-BY | Descartado |
| **Vosk** | Sí | "≈Whisper accuracy on clean audio" según un usuario [V débil]\[61\] | Muy ligero | Apache-2.0 | Opción de respaldo. Peor con ruido (sin datos) |
| **faster-whisper** | No nativo | Igual que Whisper | S/D en esta investigación | MIT | Sin ventaja clara frente a whisper.cpp |
| **Qwen3-ASR 0.6B** (sherpa-onnx) | Offline | S/D para español | CPU | — | Alternativa a evaluar |

**Recomendación STT (dos pasadas):**

1. **Primera pasada:** Moonshine Small Streaming ES. Da parciales para el arranque especulativo del LLM y para el ruteo regex mientras aún hablas.
2. **Segunda pasada al fin de turno:** Parakeet TDT 0.6B v3 int8 sobre el segmento. Con un RTF de ~0,05, una frase de 3 s tarda unos 150 ms.

Hay una evidencia directa de que la segunda pasada vale la pena. En el PR #128 del repo joeblau/voice, el reconocedor en streaming dio 9,8 % de WER y la segunda pasada con Parakeet TDT v3 dio 1,7 % sobre el mismo audio [V].\[62\] Usa la segunda pasada como texto final para el LLM y para las herramientas.

Si Parakeet falla con frases cortas de comando ("abre Spotify", "sube volumen"), conserva whisper-turbo solo para frases de más de 1,5 s o aplica hotwords.

---

## 4. Detección de fin de turno con mucho ruido

### VAD

| VAD | Evidencia en ruido | Latencia | Español |
|---|---|---|---|
| **Silero VAD** | En el benchmark arXiv 2610.14607 (LibriVAD, 9 familias de ruido, SNR −5 a 20 dB), iguala a TEN solo con su ventana nativa de 32 ms y cae a AUC 0,63 con 20 ms (posible artefacto del protocolo, según los autores) [V] | Sub-ms por frame. TEN afirma que Silero tarda "several hundred milliseconds" en detectar el fin de voz [A, competidor] | Entrenado multilingüe [A]\[63\]\[64\] |
| **TEN VAD** | AUC 0,917 y F1 0,913 a 16 ms, casi insensible a la ventana [V]. **Con ruido de balbuceo (babble) a SNR bajo queda "close to chance"** [V]. El mantenedor de Silero dice que TEN "behaves not very well on real life audios" [V, parte interesada] | ~0,17 ms por frame [V, plugin de terceros] | Sin datos específicos\[63\]\[65\]\[66\]\[67\] |
| **WebRTC VAD** | Sin benchmark recogido en esta investigación | Muy bajo | Independiente del idioma |
| **Energía (tu actual)** | El RMS se queda en AUC ~0,75–0,77 frente a ~0,92 de TEN [V] | — | —\[65\] |

### Detectores de turno semánticos

| Modelo | Entrada | Español | Latencia en CPU | Licencia/uso |
|---|---|---|---|---|
| **Pipecat Smart Turn v3.2** | Audio (Whisper Tiny + clasificador, 8M) | Sí, entre 23 idiomas. Precisión en español v3.1: 90,1 % (8 MB) y 91,0 % (32 MB) [A] | "CPU inference in just 12ms", según el anuncio de Daily de Smart Turn v3 (sep-2025) [A]. Medido por terceros: ~36 ms con 2 hilos y 20 ms con 4 en ONNX int8 [V] | BSD-2, independiente de Pipecat |
| **LiveKit turn detector (MultilingualModel)** | Texto (transcripción + contexto) | Sí. Error en español de 21,5 % → 14,0 % entre v0.3.0 y v0.4.1 [A]\[41\] | ~25 ms y ~400 MB según PyPI [A]. El bot de soporte cita 50–160 ms [A]\[68\]\[69\] | Atado a LiveKit Agents |
| **LiveKit turn detector v1.0 (multimodal, 2026)** | Audio + texto | Sí (14 idiomas) [A]\[40\]\[70\] | S/D en CPU Intel | LiveKit |

Un paper independiente sobre turquía (arXiv 2610.42010) encontró que el detector multilingüe de LiveKit, con su umbral recomendado para turco, daba un 85,5 % de falsas alarmas [V].\[71\] No es español, pero muestra que **los umbrales por idioma hay que calibrarlos con tus propias grabaciones**.

### Supresión de ruido

| Herramienta | Efecto sobre el ASR | Recomendación |
|---|---|---|
| **DeepFilterNet3** | Issue #483: empeoró el WER en "about 20% at least" con Whisper sobre FLEURS [V]. En joeblau/voice, el ASR en streaming pasó de 9,8 % a 13,2 % de WER, aunque la segunda pasada con Parakeet mejoró de 1,7 % a 1,0 % [V]. Bajó el ruido de cafetería 15 dB [V] | **No lo pongas por defecto delante del ASR.** Úsalo en la rama del VAD/turno y haz una prueba A/B en tu ruido\[62\]\[72\] |
| **RNNoise** | Mismo riesgo de distorsión. Sin datos propios de ASR recogidos | Igual que DeepFilterNet, más ligero\[73\] |
| **WebRTC NS (dentro de module-echo-cancel)** | Suave. Viene incluido con el AEC | Activo por defecto con el AEC |

Un blog de un proveedor afirma mejoras del 20–40 % relativo de WER en ruido fuerte [A, marketing].\[74\] Contradice los reportes anteriores, así que mide tú mismo.

---

## 5. TTS en español en streaming con primer audio <200 ms en CPU

| TTS | Español | Primer audio en CPU | Streaming | Licencia | Veredicto |
|---|---|---|---|---|---|
| **Piper (medium)** | Sí, hay voces en español en rhasspy/piper-voices | **180 ms (texto corto) / 283 ms (largo) en un núcleo de un i9-13900K**, RTF 5,8 % [V, benchmark de VoxRT, que compite con su propio modelo; inglés] | Por oración | GPL-3.0 (el repo mantenido es OHF-Voice/piper1-gpl; el rhasspy/piper original, MIT, se archivó en oct-2025); voces MIT según fuentes secundarias | **Tu mejor apuesta hoy.** Pasa a alimentarlo por cláusula |
| **Piper (high)** | Sí | 1,4 s / 2,1 s [V] | Por oración | Ídem | Demasiado lento para el primer audio\[75\] |
| **Kyutai Pocket TTS** (100M) | **Sí:** modelo español de 6 capas y uno de 24 capas sin destilar [A]. Las voces predefinidas son inglesas; para español se recomienda clonar voz [A]\[76\] | 71 / 82 ms en el benchmark de VoxRT (inglés) [V]. "~200ms" según Kyutai [A]. Usa 2 núcleos\[77\] | Cada 80 ms | Pesos CC-BY 4.0 (con gate en HF) | **Mejor candidato a sustituir a Piper:** clonación de voz colombiana y streaming real. Sin medición en español en Intel\[75\] |
| **Supertonic 3** (99M, ONNX) | Sí (31 idiomas). Error de lectura en español 1,13 [A]\[78\]\[79\] | 1.263 caracteres/s en CPU M4 Pro [A]. Sin TTFA independiente\[78\] | Por fragmento | OpenRAIL-M\[78\] | Para probar. Solo cifras del autor\[80\] |
| **Kokoro-82M** | Sí | 1,5 s (corto) / 9,6 s (largo) en un núcleo [V]. ~3,5 s en un i7 antiguo y <1 s en M3 Pro según Kokoro-FastAPI [A] | Sintetiza el enunciado completo | Apache-2.0 | **No cumple los <200 ms en CPU**\[75\]\[81\] |
| **XTTS-v2 / F5-TTS** | Sí | ~320 ms incluso en RTX 5090 (XTTS) [A, proveedor GPU] | — | CPML (XTTS) | Descartados para CPU\[82\] |
| **Kyutai TTS 1.6B** | No (en/fr) [A]\[83\] | 220 ms en GPU [A]\[83\] | Sí | CC-BY | Descartado |

La técnica clave es **trocear por cláusula**: corta en coma o punto y coma cuando ya haya unas 5–6 palabras, no al final de la oración. El benchmark de VoxRT muestra que el primer audio de Piper y Kokoro crece con la longitud del texto, porque sintetizan el bloque completo.\[75\]

---

## 6. Barge-in y cancelación de eco en Linux

| Mecanismo | Evidencia | Uso recomendado |
|---|---|---|
| **PipeWire `libpipewire-module-echo-cancel`** (`aec/libspa-aec-webrtc`) | Documentado en el manual de PipeWire 1.4/1.6. Crea nodos virtuales "Echo Cancellation Source/Sink" [A]. Lo usan huggingface/speech-to-speech (PR #668, con barge-in por voz y "double-talk… working"), Sonia y armoryworks/voice-assistant [V] | **Activarlo cuando uses los parlantes del laptop**\[43\]\[44\]\[46\]\[84\]\[85\] |
| **WebRTC APM vía paquete livekit** (equivalente en código) | Medido con parlantes y micrófono reales: sin AEC, el VAD se disparaba en el 75 % de los frames de la propia respuesta. Con AEC, la respuesta vuelve ~27 dB atenuada y "a full reply was not heard as speech at all" (domdevz/vision PR #7) [V] | Alternativa si quieres el AEC dentro de tu proceso\[86\] |
| **speexdsp AEC** | Sin datos recogidos en esta investigación [S/D] | Solo como respaldo |

**Cómo evitan otros proyectos auto-interrumpirse:**

1. **Todo el audio del asistente sale por el sink del AEC.** armoryworks advierte: "Only audio played through the EC sink is cancelled; music from another app… is not" [A].\[46\] **Esto aplica a tu TV:** su audio no se cancela.
2. **Umbral de voz sostenida antes de interrumpir:** 384 ms en speech-to-speech [V] y 0,4 s en project-friday [A].\[43\]\[87\]
3. **Barge-in "consciente del eco":** Sonia reanuda la respuesta ante backchannels o su propia voz, y solo cancela ante habla real [A].\[44\]
4. **Pausar o bajar el volumen primero y cancelar después de confirmar** ("pause / resume / flush within ~one buffer" en Sonia) [A].\[44\]
5. **Grupo de reloj:** el AEC une micrófono y parlantes en un mismo grupo de reloj. Un micrófono USB intermitente puede hacer que los parlantes se re-sincronicen [A, armoryworks].\[46\]

---

## 7. LLMs pequeños con buen tool calling y TTFT bajo en CPU/iGPU

| Modelo | Tool calling (evidencia) | Velocidad (evidencia) | Español | Comentario |
|---|---|---|---|---|
| **granite-4.1-3b** (tu actual) | BFCL v3: 60,80 [A, IBM]. BFCL v4 medido por terceros (TOUMAII, arXiv 2611.26722): overall 37,76, live 76,54, non-live AST 87,04, "multiple" 93,0 [V] | S/D específico para el i5-12500H | Multilingüe [A] | Base sólida. Sin cadenas de razonamiento largas, así que la latencia es predecible [A]\[88\]\[89\]\[90\] |
| **granite-4.1-8b** | BFCL v3: 68,27 [A] | ~2,5x más lento que el 3B | Sí | Mejor tool calling, pero no cabe en el presupuesto de latencia en CPU\[89\] |
| **LFM2.5-1.2B-Instruct** | S/D en BFCL recogido aquí. Liquid recomienda hacer fine-tuning para casos específicos [A]\[91\] | Prefill de 2.975 tok/s y decode de 116 tok/s en un Ryzen AI 9 HX 370 (CPU, Q4_0) [A]\[22\] | Sí (LFM2 incluye español) [A]\[91\] | Candidato para la **charla** o el **ruteo**, no para herramientas críticas sin validar |
| **Qwen3-1.7B** | S/D aquí | Prefill de 2.008 tok/s y decode de 62 tok/s en HX 370 [A, tabla de Liquid]\[22\] | Sí | Comparativa publicada por un competidor |
| **Nanbeige4.1-3B** | Resultados agénticos altos [A] | Razona con cadenas largas | S/D | Mal encaje para la latencia de voz\[92\] |

**iGPU Iris Xe con Vulkan:**

- Un usuario reporta **9,7 tok/s con gemma-3-4b Q6_K** (issue #12754) [V].\[93\]
- Otro reporta un prompt eval de solo 5,22 tok/s con 16 tokens en una Iris Xe TGL con Mesa [V].\[94\]
- Blogs que afirman 15–25 tok/s para modelos de 3B en Iris Xe [A, sin metodología].\[95\]

**Conclusión: no asumas que la iGPU es más rápida que los 12 núcleos.** Corre `llama-bench` con `-ngl 0` y `-ngl 99` y quédate con el ganador. Mi expectativa, sin medir, es que la CPU gane o empate en decode.

**Técnicas para bajar el TTFT:**

1. **Cachear el prefijo.** El prompt de sistema y los esquemas de herramientas van primero y fijos. Lo que cambia (hora, contexto) va al final, como recomiendan en la discusión #20765 de llama.cpp [V].\[96\] Así, cada turno solo procesa ~30–60 tokens nuevos.
2. **Arranque especulativo con la transcripción parcial.** Cuando el VAD detecta la pausa (~200 ms), lanza el prefill con el parcial de Moonshine. Si la transcripción final coincide, ya ganaste el prefill. Si no, se descarta (cuesta poco). Las salidas con efectos (herramientas, TTS) solo se liberan tras confirmar el turno.
3. **Ruteo antes del LLM.** Tus regex sobre la transcripción parcial pueden "pre-armar" el comando y ejecutarlo al confirmar el turno, con audio de confirmación **pre-sintetizado**.
4. **Respuesta puente en las herramientas.** Un tool call exige generar ~30–50 tokens de JSON antes de ejecutar; a ~15–20 tok/s son 1,5–3 s. Emite de inmediato un "Listo, ya lo hago" cacheado y habla el resultado después.
5. **Esquemas de herramientas cortos** y pocas herramientas por turno. Usa un enrutador que filtre cuáles exponer.
6. **Confirmación determinista** para apagar el equipo: un diálogo de sí/no manejado por código y no por el LLM.

---

## Arquitectura recomendada

```
Mic ─► PipeWire echo-cancel (WebRTC AEC+NS) ─► 16 kHz, frames de 32 ms
        │
        ├─► openWakeWord (siempre activo; también sirve como "interrupción dura")
        ├─► [opcional] DeepFilterNet/RNNoise ─► Silero VAD (32 ms) o TEN VAD ─► Smart Turn v3.2 int8
        └─► Moonshine Small Streaming ES (parciales) ──► Ruteador regex/intents (sobre parciales)
                                     │                         │
                         fin de turno confirmado               ├─► comando conocido ─► acción + audio pre-sintetizado
                                     ▼                         │
                      Parakeet TDT 0.6B v3 int8 (2ª pasada) ──► llama-server/Ollama granite-4.1-3b
                                                               (prefijo cacheado, prefill especulativo,
                                                                streaming, tool calls validadas)
                                                                         │ texto por cláusula
                                                                         ▼
                                                    Piper medium es (hoy) / Pocket TTS es (a evaluar)
                                                                         │
                                                         PipeWire Echo Cancellation Sink ─► parlantes/audífonos
```

**Máquina de estados del barge-in (mientras el asistente habla):**

1. El VAD sobre el micrófono con AEC detecta ≥350–400 ms de voz → bajar el volumen del TTS a ~30 % de inmediato.
2. Moonshine produce ≥2 palabras que **no** coinciden con el texto que se está reproduciendo → cancelar LLM y TTS y vaciar el buffer. Guardar en el historial lo que ya se dijo (como hace Sonia).
3. Si en ~800 ms no hay confirmación → restaurar el volumen y continuar.
4. La wake word durante la reproducción cancela siempre. Es el mecanismo más robusto con la TV encendida.
5. **Con audífonos, desactiva el AEC** (no hace falta y añade procesamiento) y baja el umbral a ~250 ms.

**Asignación de núcleos sugerida en el i5-12500H (4P+8E):** LLM en los 4 núcleos P (8 hilos); STT y VAD en 4 núcleos E; TTS en 2 núcleos E; el resto queda para el sistema. Fija la asignación con `taskset` o con `CPUAffinity` de systemd. Valida con mediciones.

### Presupuesto de latencia (desde que dejas de hablar hasta el primer audio)

| Etapa | Ruta "comando" (regex) | Ruta "conversación" (LLM) | Base de la estimación |
|---|---|---|---|
| Silencio hasta que el VAD declara pausa | 200–250 ms | 200–250 ms | Configurable. Hoy son 700 ms |
| Smart Turn v3.2 | 20–40 ms | 20–40 ms (en paralelo) | [V] 20–36 ms en CPU\[97\] |
| STT final (Parakeet sobre ~3 s) | 100–150 ms | 100–150 ms (solapado con el prefill especulativo) | RTF ~0,05 [V]\[49\] |
| Ruteo regex/intents | <5 ms | <5 ms | — |
| Prefill del LLM (~40 tokens nuevos, prefijo cacheado) | — | 100–250 ms (arrancado en la pausa, mayormente oculto) | Estimación, **medir** |
| Decode hasta la primera cláusula (~6–8 tokens) | — | 300–450 ms a ~18–25 tok/s | Estimación, **medir** |
| TTS primer audio | 0 ms (audio pre-sintetizado) o ~180 ms | 80–200 ms | [V] Piper 180 ms; Pocket 71 ms (inglés)\[75\] |
| Salida PipeWire | 20–40 ms | 20–40 ms | Quantum típico |
| **Total** | **~350–500 ms** | **~750–950 ms** | Comandos: objetivo cumplido. Charla: en el límite |

Para llevar la ruta conversacional de forma consistente por debajo de 800 ms tienes tres palancas:

- **(a)** Un decode ≥25 tok/s, lo que puede exigir un modelo de 1–2B para la charla y dejar granite-3B solo para los turnos con herramientas.
- **(b)** Una frase puente breve generada por plantilla ("Mmm, déjame ver…") en las preguntas abiertas.
- **(c)** Bajar el silencio del VAD a ~150 ms y confiar más en Smart Turn, a costa de más cortes prematuros.

---

## Recomendaciones (en orden)

1. **Semana 1, endpointing:** cambia la energía y los 0,7 s por Silero VAD (32 ms) con un silencio mínimo de 200–250 ms + Smart Turn v3.2 int8, con un tope de 1,2 s si Smart Turn dice "incompleto". Graba 50 frases tuyas con ruido real y mide los cortes prematuros. Esta sola medida debería ahorrar ~400 ms.
2. **Semana 1, LLM:** pasa a `llama-server` o fija `keep_alive` en Ollama. Ordena el prompt para maximizar el prefijo cacheado. Corre `llama-bench` en CPU frente a Vulkan con granite-4.1-3b Q4_K_M. Implementa el audio pre-sintetizado para los comandos regex.
3. **Semana 2, STT:** integra Moonshine Small Streaming ES (parciales) + Parakeet TDT v3 int8 en sherpa-onnx (final). Compara el WER contra whisper-turbo con *tus* grabaciones en español colombiano y con ruido. Si Parakeet falla en comandos cortos, añade hotwords con nombres de apps y de la TV.
4. **Semana 2, TTS:** pasa a envío por cláusula en Piper. Evalúa Pocket TTS español (6 capas, `--quantize`) clonando una voz colombiana.\[76\] Mide el TTFA en tu CPU.
5. **Semana 3, barge-in:** activa `module-echo-cancel` con sink y source dedicados (`priority.session = 0` para no cambiar los dispositivos por defecto, como hace project-friday).\[87\] Implementa la máquina de estados de arriba. Mantén la wake word como interrupción dura.
6. **Herramientas:** valida cada tool call contra un esquema y una lista blanca. "Apagar el equipo" siempre lleva confirmación por código. Registra las llamadas fallidas para un posible fine-tuning con LoRA (Liquid e IBM lo sugieren para casos específicos).\[91\]
7. **Revisión trimestral:** LFM3-Audio-2B y Voxtral Realtime en llama.cpp son las dos piezas que podrían cambiar la arquitectura en 2027.

---

## Riesgos

1. **Español colombiano sin benchmarks.** Moonshine se evaluó en FLEURS y MLS (español europeo de audiolibros),\[52\] y Parakeet en FLEURS.\[48\] Nadie midió habla espontánea colombiana con ruido. Las cifras de WER pueden empeorar mucho.
2. **Comandos cortos.** Parakeet v3 da 24,44 % de WER en frases cortas frente a ~3 % en FLEURS (parakeet-es) [V].\[51\] Los comandos de voz son justamente frases cortas.
3. **Ruido de voces (TV, personas).** TEN VAD queda cerca del azar con babble a SNR bajo [V].\[67\] Ni el VAD ni el AEC distinguen tu voz de la de la TV. **El audio de la TV no se cancela**, porque no pasa por el sink del AEC.\[46\] Esto puede producir barge-ins falsos y turnos que nunca terminan. Mitigaciones: wake word como requisito para el barge-in cuando la TV está encendida; bajar o silenciar la TV al despertar al asistente (ya la controlas); a futuro, un VAD personal o verificación de hablante.
4. **Supresión de ruido contraproducente.** DeepFilterNet empeoró el ASR en dos reportes independientes [V].\[62\]\[72\] Sin una prueba A/B, puede degradar tu STT.
5. **Contención de CPU.** STT en streaming, VAD, Smart Turn, LLM y TTS comparten 12 núcleos. Los picos del LLM pueden retrasar el VAD o el TTS y causar audio entrecortado. Fija afinidades y prioridades.
6. **Rendimiento de la iGPU incierto.** Hay regresiones de Vulkan reportadas en Iris Xe (issue #12754) y prompt eval muy lento en algunos setups [V].\[93\]\[94\] No confíes en la iGPU sin medir.
7. **Fiabilidad del tool calling en 3B.** BFCL v4 overall 37,76 para granite-4.1-3b [V].\[90\] El rendimiento es bueno en llamadas simples o múltiples y débil en multi-turn. Las llamadas erróneas con efectos físicos (TV, apagado) exigen validación y confirmación.
8. **Latencia de los tool calls.** Generar el JSON completo antes de ejecutar añade 1,5–3 s si no usas respuesta puente.
9. **Arranque especulativo:** riesgo de efectos secundarios si se ejecuta una herramienta con una transcripción parcial errónea. Ejecuta solo tras confirmar el turno.
10. **Licencias:**
    - `piper-tts` es GPL-3.0 (el repo mantenido es OHF-Voice/piper1-gpl; el rhasspy/piper MIT se archivó en oct-2025).
    - Los pesos de Pocket TTS son CC-BY 4.0 y tienen gate.\[75\]
    - Las LFM tienen la LFM Open License (tope de ingresos).\[25\]
    - Los modelos Moonshine no-streaming son no comerciales.\[54\]
    - NemotronLabs es solo para investigación.\[5\]
11. **Madurez de las fuentes de 2026.** Muchos datos vienen de preprints de arXiv de 2026, repos pequeños o blogs de proveedores (Liquid compara con sus propios modelos; VoxRT con el suyo; TEN contra Silero). Trata esas cifras como orientativas.
12. **AEC con parlantes a 2 m.** La ganancia de ~27 dB se midió en otro hardware [V].\[86\] Laptops con micrófonos cerca de los parlantes pueden saturar el AEC con el volumen alto. Mantén el volumen moderado o usa audífonos para la máxima fiabilidad.

## Caveats

- No pude verificar con fuentes primarias GLM-4-Voice, Mini-Omni, LLaMA-Omni, Home Assistant/Wyoming 2025-2026, RealtimeSTT/RealtimeTTS ni speexdsp. Esas filas están marcadas como no verificadas.
- No encontré ninguna medición de latencia de primer audio en CPU para ningún modelo end-to-end, ni datos de whisper.cpp large-v3-turbo en Iris Xe.
- Los presupuestos de prefill y decode del LLM son estimaciones que debes reemplazar por tus mediciones con `llama-bench`.

## Fuentes

1. [Open Source Speech-to-Speech Models (2026), Compared](https://vdf.ai/blog/open-source-speech-to-speech-models/)
2. [Unmute](https://kyutai.org/unmute/)
3. [Open-Source Speech-to-Speech Models for Phone Calls](https://www.dograh.com/hub/blogs/open-source-speech-to-speech-models)
4. [README.md · nvidia/personaplex-7b-v1 at main](https://huggingface.co/nvidia/personaplex-7b-v1/blob/main/README.md)
5. [overview.md · nvidia/NVIDIA-NemotronLabs-VoiceChat-11B at 1e20e3737cd63b67a4439c83670b5369848f96b3](https://huggingface.co/nvidia/NVIDIA-NemotronLabs-VoiceChat-11B/blob/1e20e3737cd63b67a4439c83670b5369848f96b3/overview.md)
6. [PersonaPlex-7B-v1 NVIDIA: Human-Like Speech Model](https://collabnix.com/nvidia-personaplex-7b-v1-the-full-duplex-speech-model-that-talks-like-a-human/)
7. [README.md · sesame/csm-1b at main](https://huggingface.co/sesame/csm-1b/blob/main/README.md)
8. [Sesame (AI company)](https://aiwiki.ai/wiki/sesame)
9. [Sesame AI: CSM Voice Model, Maya & Miles Assistants](https://vantaige.io/ai-tool/sesame-ai)
10. [ggml-org/sesame-csm-1b-GGUF · Hugging Face](https://huggingface.co/ggml-org/sesame-csm-1b-GGUF)
11. [mtmd : support Qwen 2.5 Omni (input audio+vision, no audio output) by ngxson · Pull Request #13784 · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/pull/13784)
12. [How to run Qwen2.5-Omni GGUF with llama-mtmd-cli locally? · ggml-org/llama.cpp · Discussion #13949 · GitHub](https://github.com/ggml-org/llama.cpp/discussions/13949)
13. [Qwen2.5-Omni audio: clips are padded to 30 s and the encoder does not use 2 s windows · Issue #31796 · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/issues/31796)
14. [(Planning) Support audio output in mtmd · Issue #21956 · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/issues/21956)
15. [Qwen3-Omni and Qwen2.5-Omni: support the thinker with its audio and vision towers · Issue #559 · christopherthompson81/inference.rs · GitHub](https://github.com/christopherthompson81/inference.rs/issues/559)
16. [Ultravox v0.6 70B](https://www.baseten.co/library/ultravox-v0-6-70b/)
17. [fixie-ai/ultravox-v0\_6-llama-3\_3-70b — Audio-text-to-text model](https://www.syncdev.com/models/hf-fixie-ai-ultravox-v0-6-llama-3-3-70b)
18. [server : support audio input by ngxson · Pull Request #13714 · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/pull/13714)
19. [https://raw.githubusercontent.com/ggml-org/llama.c...](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/docs/multimodal.md)
20. [fixie-ai/ultravox-v0\_6-gemma-3-27b · Hugging Face](https://huggingface.co/fixie-ai/ultravox-v0_6-gemma-3-27b)
21. [README.md · LiquidAI/LFM2.5-Audio-1.5B at main](https://huggingface.co/LiquidAI/LFM2.5-Audio-1.5B/blob/main/README.md)
22. [Introducing LFM2.5: The Next Generation of On-Device AI](https://www.liquid.ai/blog/introducing-lfm2-5-the-next-generation-of-on-device-ai)
23. [Mikel on X: "This is wild for local AI. 🤯 LFM2.5-Audio-1.5B running fully on CPU. Real-time Text-to-Speech & ASR. Interleaved. Fast. ⚡️ Powered by @ggerganov's llama.cpp. The local audio ecosystem is becoming incredibly elegant. Zero latency, 100% privacy. The gap is closing. 👇" / X](https://x.com/MikelEcheve/status/2008571762880245996)
24. [Liquid AI LFM3: Tiny 2B models for speech, vision and video land in Ollama](https://tokenstrom.com/posts/liquid-ai-s-lfm3-tiny-2b-models-for-speech-vision-and-video-land-in-ol/)
25. [LiquidAI LFM2.5 Review 2026: Edge AI on a Raspberry Pi — With a License Catch](https://aifoss.dev/blog/lfm2-5-liquidai-family-review-2026/)
26. [LFM2.5-Audio-1.5B - Liquid AI Docs](https://docs.liquid.ai/lfm/models/lfm25-audio-1.5b)
27. [LiquidAI/LFM3-Audio-2B · Hugging Face](https://huggingface.co/LiquidAI/LFM3-Audio-2B)
28. [Liquid AI LFM3 Explained: Small Multimodal Models for Local AI Agents](https://gauab.com/en/articles/liquid-ai-lfm3-small-multimodal-local-ai-agents)
29. [Liquid AI's LFM3-Audio-2B Brings Local Voice Chat, TTS and Tool Calls in 18 Languages](https://artrealmai.com/article/liquid-ai-lfm3-audio-2b-open-weights-local-voice-model)
30. [feat(speech): add LlamaCppLiveAsrAdapter and public streaming routing by leehack · Pull Request #2055 · leehack/llamadart · GitHub](https://github.com/leehack/llamadart/pull/2055)
31. [Full-duplex voice models compared, which ones qualify](https://pasqualepillitteri.it/en/news/37964/full-duplex-voice-models-compared)
32. [NemotronLabs VoiceChat: An Open Full-duplex Speech-to-Speech Model with Tool Calling Capabilities](https://arxiv.org/html/2609.21967v1)
33. [GitHub - hyzhang24/DuplexSLA: DuplexSLA: A Full-Duplex Spoken Language Model with Synchronized Speech, Language, and Action · GitHub](https://github.com/hyzhang24/DuplexSLA)
34. [GitHub - tc-mb/llama.cpp-omni: Omni inference in C/C++ · GitHub](https://github.com/tc-mb/llama.cpp-omni)
35. [A frontend-backend architecture for tool calls in full-duplex speech models](https://arxiv.org/pdf/2609.19334)
36. [GitHub - kyutai-labs/unmute: Make text LLMs listen and speak · GitHub](https://github.com/kyutai-labs/unmute)
37. [Welcome to Unmute - Unmute](https://www.mintlify.com/kyutai-labs/unmute/introduction)
38. [Moonshine Speech-to-Text - Pipecat](https://docs.pipecat.ai/api-reference/server/services/stt/moonshine)
39. [GitHub - pipecat-ai/smart-turn · GitHub](https://github.com/pipecat-ai/smart-turn)
40. [LiveKit turn detector](https://docs.livekit.io/agents/logic/turns/turn-detector/)
41. [Improved end-of-turn model cuts voice AI interruptions 39%](https://livekit.com/blog/improved-end-of-turn-model-cuts-voice-ai-interruptions-39)
42. [livekit/turn-detector · Hugging Face](https://huggingface.co/livekit/turn-detector)
43. [Feat/linux echo cancellation by HafsatiMohammed · Pull Request #668 · huggingface/speech-to-speech · GitHub](https://github.com/huggingface/speech-to-speech/pull/668)
44. [GitHub - grigio/sonia-assistant: Sonia - Local Voice Assistant in less than 13GB of RAM, TTS/STT, No Dedicated GPU required, Skills supported · GitHub](https://github.com/grigio/sonia-assistant)
45. [Evalgent - Pipecat Interruption Strategy and Smart Turn v3 on Phones](https://www.evalgent.com/blog/pipecat-interruption-strategy-smart-turn)
46. [GitHub - armoryworks/voice-assistant: Low-latency local voice assistant: Whisper, a small local LLM and Kokoro on your own GPU, with a wake word and a task inbox · GitHub](https://github.com/armoryworks/voice-assistant)
47. [Benchmarking Automatic Speech Recognition Tools for Iberian Languages](https://arxiv.org/pdf/2609.36920)
48. [moondream/parakeet-redux · Hugging Face](https://huggingface.co/moondream/parakeet-redux)
49. [GitHub - mil-ad/parakeet-tdt-0.6b-v3-fastapi-openai: A FastAPI wrapper for NVIDIA's new parakeet 0.6b v3 TTS 600m model designed for high-quality multilingual speech recognition, beating Whisper Large v3 and Whisper Large v3 turbo with blazing fast speeds on CPU. · GitHub](https://github.com/mil-ad/parakeet-tdt-0.6b-v3-fastapi-openai)
50. [Maximilian228/Geode-STT-parakeet-v3 · Hugging Face](https://huggingface.co/Maximilian228/Geode-STT-parakeet-v3)
51. [solucionesft/parakeet-es · Hugging Face](https://huggingface.co/solucionesft/parakeet-es)
52. [moonshine-ai/moonshine-streaming-small-es · Hugging Face](https://huggingface.co/moonshine-ai/moonshine-streaming-small-es)
53. [GitHub - JacobTheJacobs/stt-models · GitHub](https://github.com/JacobTheJacobs/stt-models)
54. [moonshine/docs/models/available-models.md at main · moonshine-ai/moonshine · GitHub](https://github.com/moonshine-ai/moonshine/blob/main/docs/models/available-models.md)
55. [Moonshine — sherpa 1.3 documentation](https://k2-fsa.github.io/sherpa/onnx/moonshine/index.html)
56. [Voxtral vs Whisper 2026: WER Benchmarks, Streaming & Hardware](https://weesperneonflow.ai/en/blog/2026-03-31-voxtral-whisper-open-source-speech-models-comparison-2026/)
57. [llama.cpp b11675](https://freedom.tech/posts/2026-10-16-llama-cpp/)
58. [Best Open Source Speech to Text Models in 2026: 10 Ranked](https://micdrop.dev/blog/top-open-source-speech-to-text-models)
59. [Streaming speech engines for the companion: Voxtral Realtime, Nemotron 3.5 · Issue #48 · amngy/glossa · GitHub](https://github.com/amngy/glossa/issues/48)
60. [kyutai-labs/delayed-streams-modeling](https://deepwiki.com/kyutai-labs/delayed-streams-modeling)
61. [GitHub - BrentBaccala/asr: Streaming speech recognition — Voxtral dual-stream \[Remote\]/\[Local\] phone-call transcription TUI + alternative ASR scripts · GitHub](https://github.com/BrentBaccala/asr)
62. [Research spike: noise suppression on the ASR and verification paths (VPIO vs DeepFilterNet3) (#51) by joeblau · Pull Request #128 · joeblau/voice · GitHub](https://github.com/joeblau/voice/pull/128)
63. [❓ Questions / Help / Support · snakers4/silero-vad · Discussion #692 · GitHub](https://github.com/snakers4/silero-vad/discussions/692)
64. [Window Size Matters: Benchmarking Voice Activity Detectors in Noise](https://arxiv.org/html/2610.14607)
65. [1 Window Size Matters: Benchmarking Voice Activity Detectors in Noise](https://arxiv.org/pdf/2610.14607)
66. [GitHub - dangvansam/livekit-plugins-tenvad: TEN VAD low-latency voice activity detection for real-time streaming, integrated with livekit-agents · GitHub](https://github.com/dangvansam/livekit-plugins-tenvad)
67. [(PDF) Window Size Matters: Benchmarking Voice Activity Detectors in Noise](https://www.researchgate.net/publication/415749182_Window_Size_Matters_Benchmarking_Voice_Activity_Detectors_in_Noise)
68. [livekit-plugins-turn-detector · PyPI](https://pypi.org/project/livekit-plugins-turn-detector/1.0.22/)
69. [list all language supported by MultilingualModel LiveKit Community #ask-ai](https://www.linen.dev/s/livekit-users/t/32680568/list-all-language-supported-by-multilingualmodel)
70. [Towards Multilingual End-of-Turn Detection using Frozen Speech Encoders](https://arxiv.org/pdf/2610.39755)
71. [TurnTurk-GPT: Text-Based Turn-Taking Prediction for Turkish](https://arxiv.org/pdf/2610.42010)
72. [Deepfilternet degrades Sound Quality for Speech-to-Text Transcription · Issue #483 · Rikorose/DeepFilterNet · GitHub](https://github.com/Rikorose/DeepFilterNet/issues/483)
73. [How does it compare to rnnoise?](https://news.ycombinator.com/item?id=36223366)
74. [Speech Recognition Accuracy in Noise: Best APIs, 2026 WER](https://www.forasoft.com/blog/article/speech-recognition-accuracy-noisy-environments)
75. [Small CPU text-to-speech models compared: Piper, Kokoro, pocket-tts and Linnet on one core](https://huggingface.co/blog/VoxRT/small-cpu-text-to-speech-models-compared-piper-kok)
76. [Releases · kyutai-labs/pocket-tts · GitHub](https://github.com/kyutai-labs/pocket-tts/releases)
77. [kyutai/pocket-tts · Hugging Face](https://huggingface.co/kyutai/pocket-tts)
78. [Supertonic 3: 99M On-Device TTS With ONNX, 31 Languages, and 1,200+ Chars/sec - Mervin Praison](https://mer.vin/2026/06/supertonic-3-99m-on-device-tts-with-onnx-31-languages-and-1200-chars-sec/)
79. [supertonic/README.md at main · supertone-oss-archive/supertonic · GitHub](https://github.com/supertone-inc/supertonic/blob/main/README.md)
80. [Supertonic — lightning-fast on-device multilingual TTS via](https://ai-trove.com/en/supertonic)
81. [GitHub - remsky/Kokoro-FastAPI: Dockerized OpenAI-compatible wrapper for Kokoro-82M text-to-speech w/multiplatform CPU, AMD, NVIDIA GPU PyTorch; multi-speaker, clone-tuning, caption timestamps, SSML, websockets, optional readalong web UI · GitHub](https://github.com/remsky/Kokoro-FastAPI)
82. [Kokoro vs XTTS-v2: Low-Latency TTS Comparison GIGAGPU](https://gigagpu.com/kokoro-vs-xtts-v2-low-latency-tts/)
83. [AiMatch.pro](https://aimatch.pro/tool/name/kyutai-tts)
84. [libpipewire-module-echo-cancel(7) — Arch manual pages](https://man.archlinux.org/man/libpipewire-module-echo-cancel.7.en)
85. [libpipewire-module-echo-cancel - Echo Cancel - Manual Page](https://hexmos.com/freedevtools/man-pages/miscellaneous/miscellaneous-diversions/libpipewire-module-echo/)
86. [Echo cancellation on Windows by ijoshi129 · Pull Request #7 · domdevz/vision · GitHub](https://github.com/domdevz/vision/pull/7)
87. [feat(linux): talk over a spoken answer to stop it and ask by sreevarshan-xenoz · Pull Request #369 · sreevarshan-xenoz/project-friday · GitHub](https://github.com/sreevarshan-xenoz/project-friday/pull/369)
88. [Granite 4.1 LLMs: How They’re Built](https://huggingface.co/blog/ibm-granite/granite-4-1)
89. [unsloth/granite-4.1-3b-GGUF · Hugging Face](https://huggingface.co/unsloth/granite-4.1-3b-GGUF)
90. [TOUMAII: A 4.5M-Pair Tool-Calling Preference Dataset and Its Source-Agnostic Generator](https://arxiv.org/pdf/2611.26722)
91. [LFM2-1.2B / README.md](https://huggingface.co/LiquidAI/LFM2-1.2B/blob/26bb21ffbfe2d9527e007758ddddb3700955d2af/README.md)
92. [Nanbeige4.1-3B: A Small General Model that Reasons, Aligns, and Acts](https://arxiv.org/pdf/2602.13367)
93. [Misc. bug: Vulkan performance regression on Iris Xe · Issue #12754 · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/issues/12754)
94. [Accelerating LLMs on Debian 13: Setting up CUDA for llama.cpp](https://ozkanpakdil.github.io/posts/my_collections/2026/2026-03-20-cuda-llamacpp-debian-13/)
95. [Local AI Performance on Integrated Graphics with Vulkan Offload](https://zenvanriel.com/ai-engineer-blog/local-ai-integrated-graphics-vulkan-offload/)
96. [Questions about llama.cpp parameters in a Vulkan Backend · ggml-org/llama.cpp · Discussion #20765 · GitHub](https://github.com/ggml-org/llama.cpp/discussions/20765)
97. [Smart Turn v3.2 — End-of-Turn Detection, 8M Params, CoreML + ONNX](https://soniqo.audio/guides/turn)
