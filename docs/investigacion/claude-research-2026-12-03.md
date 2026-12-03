# Catálogo 2025–2026 de tecnologías para mejorar BMO (asistente de voz local en español, Intel Alder Lake + Iris Xe)

Lo que más reduciría la latencia de BMO hoy son tres cambios: pasar el STT a un modelo *streaming* (Nemotron 3.5 ASR Streaming 0.6B en sherpa-onnx, que ya usas), servir el LLM con llama.cpp u OpenVINO GenAI sobre la Iris Xe con decodificación especulativa MTP, y probar un TTS de nueva generación de unos 100 M de parámetros (Pocket TTS o Supertonic 3). Debajo va el catálogo completo, pieza por pieza. Pediste no filtrar, así que incluyo también lo que no pude verificar y lo marco con **[no verificado]**.

## TL;DR

- **El mayor ahorro está en el STT y en el prefill del LLM, no en el TTS.** Nemotron 3.5 ASR Streaming 0.6B (11‑jun‑2026, ONNX int8 en sherpa-onnx, 40 locales con español, fragmentos de 80–1120 ms) transcribe mientras hablas, en vez de los ~3 s que tarda whisper.cpp al final de la frase. Para el LLM, llama.cpp ya incorpora MTP (PR #22673, 16‑may‑2026); su autor dice que suele ver «a steady-state acceptance of around 75% with 3 draft tokens, which is more than >2x speed-up over baseline». OpenVINO 2026.4/2026.5 trae MTP, EAGLE‑3 y ASRPipeline para la iGPU Intel.
- **Modelos nuevos que encajan con tus restricciones (ONNX/GGUF, CPU o iGPU, español):** Qwen3.5 0.8B/2B/4B (marzo 2026; multimodales, con tool calling, sirven también para visión en lugar de moondream), LFM3‑1.7B y LFM3‑Audio‑2B (27‑oct‑2026; 18 idiomas, tool calling, GGUF/ONNX/OpenVINO), Granite 4.1 3B (29‑abr‑2026; BFCL v3 60,8), Pocket TTS en español (100 M, CPU), Supertonic 3 (99 M, ONNX, 31 idiomas) y NeuTTS Nano Spanish (0,2 B, GGUF, clonación de voz).
- **Trampas que conviene conocer antes de migrar:** livekit‑wakeword v2 (nov‑2026) ya no es compatible con openWakeWord; IPEX‑LLM está archivado desde el 28‑ene‑2026 y tiene problemas de seguridad conocidos; el repositorio original de Supertonic quedó archivado el 9‑sep‑2026; Voxtral Mini 4B Realtime va a 0,22× tiempo real en CPU (más lento que el audio); y los agentes que se auto‑mejoran (DGM, HyperAgents) se publicaron con modelos de frontera en la nube: la DGM con sandbox y supervisión humana, y HyperAgents con Sonnet 4.5 según Roesner y Kohno («Reflections on Trusting Trust, Revisited», arXiv 2609.17817).

---

## Key Findings (lectura rápida)

1. **STT streaming = la mayor victoria.** Pasar de «grabar → transcribir todo» a «transcribir mientras hablas» elimina casi toda la latencia de transcripción. Nemotron 3.5 tiene paquetes oficiales int8 de sherpa-onnx con fecha 2026‑06‑11, y tú ya tienes sherpa-onnx instalado por Parakeet.
2. **Tu LLM está limitado por el prompt de 3.300 tokens.** Lo que más pesa es el *prefill*, no los tokens que genera. Hay tres palancas: reutilizar la caché KV del prompt de sistema y las herramientas (llama-server lo hace), mover el cómputo a la Iris Xe (Vulkan u OpenVINO) y usar MTP para la fase de generación. Ojo: según el PR #22673, «Prompt processing (PP) speed typically takes a negative hit when MTP is enabled», así que MTP no ayuda con el prefill.
3. **El ecosistema Intel cambió.** IPEX‑LLM está muerto. Los caminos vigentes son OpenVINO 2026.x (GenAI, Model Server y, en la 2026.5, un frontend GGUF en *preview*), los backends Vulkan y SYCL de llama.cpp, y Ollama con Vulkan activado por defecto (versión estable 0.40.19, 26‑nov‑2026).
4. **Los modelos de voz a voz pequeños ya son reales**, aunque pesan más que tu cadena actual: LFM3‑Audio‑2B, LFM3‑Omni‑2B y Gemma 4 E2B/E4B con entrada de audio, que llama.cpp ya admite en streaming vía /v1/realtime (PR #31965).
5. **Verificación de hablante:** sherpa-onnx trae `SpeakerEmbeddingExtractor` y `SpeakerEmbeddingManager` con modelos ONNX de entre 20 y 85 MB (WeSpeaker, CAM++, TitaNet). Es la forma más directa de que BMO «solo te obedezca a ti», sin PyTorch.

---

## 1. Wake word («bmo»)

| Tecnología | Qué es / qué toca | Enlace · fecha/versión | Local CPU/iGPU · formato · RAM | Qué mejora | Español |
|---|---|---|---|---|---|
| **livekit‑wakeword v1 (cabeza conv‑attention)** | Sustituye tu cabeza de regresión logística por un clasificador conv1D + autoatención sobre los mismos embeddings de openWakeWord (16×96) | github.com/livekit/livekit-wakeword · PyPI 0.1.x–0.2.2 | CPU, ONNX; usa el mismo front‑end que openWakeWord | Según LiveKit, «100x fewer false positives than openWakeWord». Entrena con focal loss, mixup de embeddings, 3 fases y promediado de checkpoints | Independiente del idioma (entrena con tu frase) |
| **livekit‑wakeword v2** | Reescritura con encoders propios de LiveKit y modelos streaming | Mismo repositorio · anunciada el 3‑nov‑2026 | CPU; 16,5 ms de CPU por segundo de audio (openWakeWord: 29,5 ms); variante «micro» con 4,4 ms | En su benchmark detecta el 89 % de las activaciones con 0,5 falsas alarmas por hora (openWakeWord: 46 %). Entrena en 11 min frente a 94 | Independiente del idioma. **Ojo:** «Models from the deprecated implementation are not compatible with the new clients»; ya no es compatible con openWakeWord y hay que reentrenar. Un modelo detecta una sola frase |
| **nanowakeword 3.0** | Motor alternativo citado en el benchmark de LiveKit | (benchmark de livekit‑wakeword) | CPU | 49 % de detección con 0,5 FA/h | Independiente del idioma |
| **microWakeWord** | Motor ultraligero (ESPHome) | (benchmark de livekit‑wakeword) | CPU, 2,2 ms/s | Mínimo consumo, menos precisión (0 % con 0,5 FA/h en ese benchmark) | Independiente del idioma |
| **ViolaWake** | Motor alternativo (pista del usuario) | **[no verificado]** | — | — | — |
| **Cadena wake word → verificación de hablante** | Idea: confirmar con un embedding de hablante (sección 9) antes de despertar | sherpa-onnx | CPU, ONNX | Menos activaciones falsas causadas por la TV u otras personas | Independiente del idioma |

**Lectura:** si te quedas en el ecosistema openWakeWord, la cabeza conv‑attention de la v1 es la mejora directa sobre tu regresión logística. La v2 da mejores números, pero obliga a migrar de cliente y a reentrenar.

---

## 2. Detección de voz y fin de turno

| Tecnología | Qué es / qué toca | Enlace · fecha/versión | Local · formato · RAM | Qué mejora | Español |
|---|---|---|---|---|---|
| **Smart Turn v3.2** (lo que usas) | Detector de fin de turno | Pipecat | CPU, ONNX de unos 8 MB, 23 idiomas | Referencia | Sí |
| **voxturn v1** | Speech‑LLM de 0,8 B que responde en una pasada: ¿terminó el turno?, ¿cuándo seguirá?, ¿es interrupción o solo un «ajá»? | huggingface.co/AustinXiao/voxturn · arXiv 2610.21150 (oct‑2026) · plugins para Pipecat y LiveKit | Pesos en safetensors + Python; **no es ONNX**, así que probablemente necesita PyTorch. Los 8,3 ms por decisión son del artículo y el hardware no está claro | 11,5 % de cortes falsos en inglés a 300 ms; la mejor media de 14 idiomas entre los modelos abiertos; 5.º de 24 en TurnBench (EOT). Con umbral 0,8 corta el 16,7 % de los turnos frente al de Smart Turn v3 en Pipecat | 14 idiomas evaluados (eot‑bench) |
| **voxturn‑personal** (preview) | Fin de turno y barge‑in que **siguen a un solo usuario inscrito** aunque otros hablen cerca | huggingface.co/AustinXiao/voxturn-personal-turn-detector | Igual que voxturn (sin ONNX) | Une fin de turno con «¿quién habla?»: ignora a terceros y a la TV. En inglés baja a 10,4 % de cortes falsos con 563 ms; mejor que v1 en 13 de 14 idiomas | Multilingüe |
| **Silero VAD** (lo que usas) | VAD | — | CPU, ONNX | — | Sí |
| **Fin de turno con el STT streaming** | Idea: usar los endpoints del transductor de Nemotron/sherpa-onnx como señal adicional | sherpa-onnx | CPU | Te ahorras un modelo | Sí |

**Lectura:** voxturn rinde más en precisión, pero rompe tu regla de «sin PyTorch» mientras no exista un export ONNX. Lo más interesante para BMO es voxturn‑personal, porque une fin de turno y verificación de hablante en un solo paso.

---

## 3. Transcripción (STT)

| Tecnología | Qué es | Enlace · fecha/versión | Local · formato · RAM | Qué mejora | Español |
|---|---|---|---|---|---|
| **Nemotron 3.5 ASR Streaming 0.6B** | FastConformer‑RNNT *cache‑aware* streaming, multilingüe, con condicionamiento por ID de idioma | Docs de sherpa-onnx (k2-fsa.github.io/sherpa/onnx/nemo/nemotron-streaming.html): paquetes `sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-{80,160,560,1120}ms-int8-2026-06-11` · onnx-community/…-onnx-int4 · NVIDIA publica también `q8_0.gguf` | CPU, ONNX int8 (encoder de unos 658 MB) o int4. Un port ONNX fp16 (codavidgarcia) reporta 3,8× tiempo real en CPU (RTF 0,287) | **Streaming real**: el texto sale mientras hablas, con latencia configurable entre 80 ms y 1,12 s. Debería eliminar casi todos tus ~3 s | Sí: «es» está entre sus 40 locales, con detección automática de idioma |
| **Qwen3‑ASR 0.6B / 1.7B (GGUF)** | Encoder de audio + decodificador Qwen3 | transcribe.cpp (github.com/handy-computer/transcribe.cpp), GGUF fijados al 19/20‑abr‑2026; la GGUF comunitaria de 1.7B salió el 6‑nov‑2026 | CPU o **Vulkan**. 0.6B Q4_K_M ≈ 590–654 MB; 1.7B Q4_K_M ≈ 1,23–1,32 GB. Pesos mapeados en memoria | Precisión: 1.7B logra 1,81 % de WER en LibriSpeech con Q4_K_M | Sí (30 idiomas con autodetección). **Sin streaming nativo** en la ruta GGUF |
| **Qwen3‑ASR en OpenVINO** | El mismo modelo dentro de OpenVINO GenAI `ASRPipeline` | OpenVINO 2026.3 (4‑ago‑2026) y 2026.4 (mejor rendimiento en GPU) | **CPU y GPU Intel (Iris Xe)**, formato IR | Te permite descargar el STT a la iGPU | Sí |
| **Voxtral Mini 4B Realtime 2602** | ASR streaming de Mistral: LM de unos 3,4 B + encoder causal de unos 970 M | huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602 (feb‑2026) · GGUF en ggml-org (llama.cpp PR #30629) y cstr (CrispASR) | GGUF Q4_K de 2,4 GB. **En CPU (4 hilos AVX2) va a RTFx 0,22×, más lento que tiempo real** | Mistral recomienda 480 ms de retraso, que considera «the sweet spot of performance and low latency». Con ese retraso, la WER media en FLEURS es 8,72 %, frente a 5,90 % del Voxtral Mini Transcribe 2.0 offline (según la página de Wiro AI), **y eso en GPU** | Sí (13 idiomas) |
| **Fun‑ASR‑Nano‑2512** | ASR de FunAudioLLM | OpenVINO 2026.4 `ASRPipeline` | CPU/GPU Intel | Alternativa ligera en OpenVINO | **[no verificado para español]** |
| **Gemma 4 E2B/E4B (audio)** | LLM con entrada de audio (STT + comprensión en un solo modelo) | llama.cpp PR #31965 (stream de audio vía /v1/realtime); OpenVINO 2026.5 (entrada de audio) | GGUF; RAM a 4 bits ≈ 2,9 GB (E2B) y 4,5 GB (E4B) | Elimina el paso de STT separado | Multilingüe. Una prueba en japonés con E2B en Ollama fue «not usable today» |
| **LFM3‑Audio‑2B** | Modelo de audio y texto (ASR, TTS y chat de voz) | docs.liquid.ai · 27‑oct‑2026 | Ver sección 7 | ASR + LLM + TTS en uno | Sí (18 idiomas) |
| **Parakeet TDT 0.6B v3 int8** (ya probado) | — | sherpa-onnx | CPU, ONNX | — | Sí |
| **Granite Speech 4.1** | ASR de IBM (pista del usuario) | **[no verificado]** | — | — | — |
| **FUTO asr4all (español)** | Pista del usuario | **[no verificado]** | — | — | — |
| **CrispASR** | Runtime ggml para Voxtral y otros | github.com/CrispStrobe/CrispASR | CPU (GGUF) | Alternativa a transcribe.cpp | Según el modelo |

**Lectura:** Nemotron 3.5 en sherpa-onnx es el cambio de menor fricción con mayor impacto. Qwen3‑ASR en OpenVINO sobre la Iris Xe es la alternativa si quieres más precisión en modo por lotes. A Voxtral 4B lo descartaría en este hardware.

---

## 4. Modelo de lenguaje (LLMs pequeños con tool calling)

| Modelo | Fecha | Formatos | RAM aprox. | Tool calling | Español | Notas |
|---|---|---|---|---|---|---|
| **Granite 4.1 3B** (tu modelo actual) | 29‑abr‑2026 | GGUF (Unsloth), Ollama `granite4.1:3b` | ~2 GB en Q4 | Nativo; BFCL v3: 60,8 (8B: 68,3) | 12 idiomas | Apache 2.0, contexto de 131K |
| **Granite‑4.1‑3B‑LLMON‑preview** | 12‑nov‑2026 | HF | ~igual | «Enhanced tool calling» con un formato de prompt estructurado (LLMON) | — | Experimental: cada bloque del prompt se puede direccionar, lo que podría ayudar a reutilizar el contexto |
| **Granite 4.2** | Pista del usuario | — | — | — | — | **[no verificado]** |
| **Qwen3.5 0.8B / 2B / 4B** | 2‑mar‑2026 | GGUF, Ollama (`qwen3.5:0.8b` 1,2–1,3 GB; `2b` 2,7–3,1 GB; `4b` 3,3–4,0 GB), OpenVINO | 0.8B/2B: ~3–3,5 GB a 4 bits | Sí (parser `qwen3_coder`) | Sí (201 idiomas declarados) | **Multimodal (texto, imagen y vídeo)**, contexto de 262K, Apache 2.0. 4B/9B arrancan en modo *thinking* (más latencia); 0.8B/2B responden directo. Tiene MTP en OpenVINO |
| **LFM3‑1.7B** | 27‑oct‑2026 | GGUF, ONNX, **OpenVINO (4 bits)**, MLX | ~1 GB en cuantizado | Sí (orientado a agentes) | Sí (16 idiomas, entre ellos español) | Contexto de 256K. Según Liquid, supera a LFM2.5‑2.6B con un 35 % menos de parámetros. Licencia LFM Open License v1.0, con límite de ingresos |
| **LFM2.5‑1.2B / LFM2.5‑2.6B** | 2025–2026 | GGUF; OpenVINO 2026.3 (LFM2.5‑1.2B en CPU, GPU y NPU) | ~1–2 GB | OVMS añadió *tool parser* para LFM2.5 | Sí | Generación anterior a LFM3 |
| **MiniCPM5‑1B** | 2026 | OpenVINO 2026.3 (CPU/GPU) | ~1 GB | OVMS añadió *tool parser* para MiniCPM5‑1B | **[no verificado]** | — |
| **Gemma 4 E2B / E4B** | 2026 | GGUF, Ollama, OpenVINO | 2,9 / 4,5 GB a 4 bits | Sí (function calling) | Multilingüe | Entrada de imagen y audio; MTP en llama.cpp (PR #24282, 8‑jun‑2026) |
| **SmolLM3‑3B** | — | OpenVINO 2026.3 (CPU, GPU, NPU) | ~2 GB | **[no verificado]** | Multilingüe **[no verificado]** | — |
| **xLAM‑2** | Pista del usuario | — | — | Especializado en tool calling | — | **[no verificado]** |

**Lectura:** para BMO, los candidatos claros son Qwen3.5‑2B (rápido, multimodal, tool calling, sin modo *thinking* por defecto) y LFM3‑1.7B (hecho para agentes, con OpenVINO desde el primer día). Granite 4.1 3B sigue siendo razonable; lo que más le pesa es el prefill de 3.300 tokens.

---

## 5. Motores de inferencia y aceleración Intel (Iris Xe, sin NPU)

| Motor / técnica | Qué es | Enlace · fecha/versión | Hardware | Qué mejora |
|---|---|---|---|---|
| **llama.cpp + MTP** | Decodificación especulativa con las cabezas MTP del propio modelo (`--spec-type draft-mtp`) | PR #22673, fusionado el 16‑may‑2026 (build b9180+) | CPU, Vulkan, SYCL… | Según cloudmagazin.com (27‑may‑2026), en un benchmark con una RTX 3090 en RunPod, Qwen3.6 27B pasó «from 38 to 65 tokens per second, a solid 1.7x speedup» (GPU dedicada, no iGPU). Necesita GGUF con cabeza MTP. Llegó como beta |
| **llama.cpp + MTP para Gemma 4 E2B/E4B** | Modelo asistente drafter | PR #24282, 8‑jun‑2026 | CPU/móvil | En un Galaxy S26+, 47,9 % de aceptación y +1–2 tok/s. `llama-speculative` fallaba al fusionarse |
| **llama.cpp backend Vulkan** | GPU vía Mesa ANV | — | Iris Xe | Descarga el prefill a la iGPU |
| **llama.cpp backend SYCL / OpenVINO** | Backends Intel (pista del usuario) | **[no verificado en detalle]** | Iris Xe | — |
| **OpenVINO 2026.0** | EAGLE‑3, decodificación especulativa en NPU, timestamps por palabra en Whisper | 23‑feb‑2026 | CPU/GPU | — |
| **OpenVINO 2026.3** | Pipelines `ASRPipeline`, Omni y Embedding; EAGLE‑3 para LLM y VLM; Kokoro‑82M y Qwen3‑ASR en *early release*; carga diferida de pesos | 4‑ago‑2026 | CPU/GPU (NPU en algunos modelos) | Una sola pila para STT, LLM y TTS en la Iris Xe |
| **OpenVINO 2026.4** | **MTP** para Gemma 4, Qwen3.5 y Qwen3.6 en CPU y GPU; DFlash (preview, Core Ultra 3); Fun‑ASR; ASRPipeline en Node.js | 16‑sep‑2026 | CPU/GPU | Más velocidad de generación en Iris Xe |
| **OpenVINO 2026.5** | **Frontend GGUF (preview)**, entrada de audio para Gemma 4, MTP y DFlash en Model Server | dic‑2026 | CPU/GPU/NPU | Podrías cargar tus GGUF directamente en OpenVINO |
| **OpenVINO Model Server (OVMS)** | Servidor compatible con OpenAI; modelos de audio (Kokoro TTS, Qwen3‑ASR); *tool parsers* para MiniCPM5‑1B y LFM2.5 | 2026.3+ | CPU/GPU | Alternativa a Ollama con tool calling |
| **Optimum‑Intel v2.2** | Exporta modelos de HF a OpenVINO, incluidas las cabezas MTP | HF blog, 2026 | — | Conversión |
| **Ollama con Vulkan** | Vulkan experimental desde 0.12.6 (oct‑2025); hoy `OLLAMA_VULKAN` viene activado por defecto | Versión estable 0.40.19 (26‑nov‑2026) | Iris Xe vía Mesa ANV | Cero cambios en tu código. Caveat: salida corrupta en algunas iGPU con modelos de 3B+; el arreglo documentado es `OLLAMA_FLASH_ATTENTION=0` |
| **IPEX‑LLM** | Antigua aceleración de Intel | **Archivado el 28‑ene‑2026**: «This project has been identified as having known security issues» | — | **No usar** |
| **NPU** | — | — | Alder Lake no tiene NPU | Solo aplicaría a un hardware futuro |

**Lectura:** el camino con menos riesgo es actualizar Ollama y comprobar que usa Vulkan, y luego medir llama-server con Vulkan, caché de prompt y MTP. El camino de mayor techo en Intel es OpenVINO GenAI/OVMS, ahora que acepta GGUF en preview y trae MTP para Qwen3.5.

---

## 6. Voz (TTS)

| Tecnología | Qué es | Enlace · fecha/versión | Local · formato · RAM | Qué mejora | Español |
|---|---|---|---|---|---|
| **Pocket TTS (Kyutai)** | TTS CALM de 100 M parámetros (destilado de un maestro de 313 M) con clonación de voz | github.com/kyutai-labs/pocket-tts · multilingüe desde el 4‑may‑2026; modelos en español reentrenados después (`spanish`, de 6 capas, y `spanish_24l`) | **CPU**. Según la ficha de Kyutai en HF: «Low latency, ~200ms to get the first audio chunk… ~6x real-time on a CPU of MacBook Air M4… Uses only 2 CPU cores». El blog de Kyutai (13‑ene‑2026) también midió la latencia en un Intel Core Ultra 7 165H. La versión oficial es Python/PyTorch CPU; existe **GGUF vía audio.cpp** (es‑q8, 0,23 GB) | Streaming, clonación con ~5 s de audio sin transcripción, texto de cualquier longitud | Sí. Hay un fine‑tune comunitario castellano (`inferencekey/pocket-tts-spanish-24l-castilian`). Licencia CC‑BY‑4.0 |
| **Supertonic 3** | TTS de 99 M en ONNX, pipeline de 4 etapas | supertonic3.github.io · lanzado el 29‑abr‑2026; SDK Python 1.3.1 (18‑may‑2026) con `supertonic serve`, compatible con la API de OpenAI | **CPU, ONNX Runtime**, 404 MB de assets, salida de 44,1 kHz; 5× tiempo real en CPU de 16 hilos | Velocidad y 31 idiomas; Voice Builder para voz propia; etiquetas expresivas | 31 idiomas (Supertonic 2 ya incluía español). **Ojo:** el repositorio original se archivó el 9‑sep‑2026; le cuestan los números y las monedas sin normalizar el texto. OpenRAIL‑M |
| **NeuTTS Nano Spanish** | TTS de 0,2 B con backbone LLM y códec NeuCodec | huggingface.co/neuphonic/neutts-nano-spanish · actualizado el 26‑ago‑2026 | **GGUF Q4/Q8** (llama‑cpp‑python); hay un BF16 GGUF comunitario de 446 MB | Clonación instantánea de voz; streaming solo en GGUF; port en Rust (neutts‑rs) | Sí (voz de ejemplo «mateo»). Salidas con marca de agua; licencia NeuTTS Open License 1.0; contexto de unos 30 s |
| **Kokoro‑82M** | TTS ligero | OpenVINO 2026.3 (*early release*) y OVMS | CPU/GPU Intel | TTS en la iGPU | **[no verificado para es‑CO]** |
| **Qwen3‑TTS** | TTS de Qwen (por defecto en huggingface/speech‑to‑speech) | Port GGUF con qwentts.cpp/Vulkan (pista del usuario) **[no verificado]** | — | — | Multilingüe **[no verificado]** |
| **Voxtral 4B TTS (2603)** | TTS de Mistral | GGUF q4 en voxtral‑mini‑realtime‑rs (Burn/wgpu) | GGUF, wgpu (Vulkan) | Calidad alta pero pesado (4B) | **[no verificado]** |
| **LiquidCodec (LFM3)** | Tokenizador y códec de audio | Liquid AI, oct‑2026 | ~87× tiempo real en un solo hilo de CPU (M4 Max) | Base del TTS de LFM3 | 18 idiomas |
| **Phonon (gradium/phonon‑40m‑es, GGUF)** | Pista del usuario | **[no verificado]** | — | — | — |
| **Chatterbox Multilingual** | Pista del usuario | **[no verificado]** | — | — | — |
| **Piper + ajuste fino** (lo que usas) | — | — | ONNX | — | es_MX |

**Lectura:** Pocket TTS en español es el candidato más fuerte por calidad, latencia y clonación (podrías clonar tu voz objetivo en vez de seguir afinando Piper), pero la ruta oficial usa PyTorch CPU; para cumplir tu regla, mira el GGUF de audio.cpp. Supertonic 3 es el más «ONNX puro».

---

## 7. Modelos de voz a voz (end‑to‑end) y pipelines

| Tecnología | Qué es | Enlace · fecha | Local | Español | Notas |
|---|---|---|---|---|---|
| **LFM3‑Audio‑2B** | Entra texto o audio y sale texto, voz o ambos; comprende audio y sonidos ambientales; **tool calling** | liquid.ai/blog/lfm3 · 27‑oct‑2026 | GGUF y llama.cpp/Ollama según AlphaSignal; OpenVINO solo confirmado para LFM3‑1.7B («stay tuned» para el resto) | Sí (18 idiomas) | Primer token desde 50 ms; UTMOSv2 3,83 frente a 3,22 de LFM2.5‑Audio. Se puede afinar en una sola GPU |
| **LFM3‑Omni‑2B** | Entra texto, imagen y audio; sale texto y audio | Ídem | Ídem | 18 idiomas | Podría reemplazar STT + LLM + visión + TTS |
| **LFM2.5‑Audio‑1.5B** | Generación anterior | — | GGUF | Sí | — |
| **Gemma 4 E2B/E4B** | Audio e imagen de entrada, texto de salida | llama.cpp PR #31965 | GGUF | Multilingüe | Sin salida de voz; necesitas un TTS |
| **huggingface/speech‑to‑speech** | Pipeline modular VAD → STT → LLM → TTS con protocolo OpenAI Realtime | github.com/huggingface/speech-to-speech · v0.2.10 (11‑jun‑2026) | Parcial: con Kokoro y LLM llama.cpp/Ollama (`--llm_backend`); por defecto usa el LLM de OpenAI | Según los modelos | `speech-to-speech local` lo lanza con un comando |
| **Pipecat** | Framework de pipelines de voz por *frames* | github.com/pipecat-ai/pipecat · v1.16.0 (12‑nov‑2026); 1.0 el 14‑abr‑2026 | Sí; Smart Turn v3.2 en CPU | — | BSD‑2. Tiene plugin de voxturn |
| **LiveKit Agents** | Agentes en salas WebRTC | github.com/livekit/agents · 1.8.11 (5‑nov‑2026) | Sí, pero necesita servidor LiveKit | — | Más pesado para un escritorio |
| **Kyutai Unmute** | STT y TTS streaming de baja latencia sobre cualquier LLM | github.com/kyutai-labs/unmute · último push 9‑sep‑2026 | **No en la práctica** (los servidores Rust necesitan CUDA) | — | MIT |

---

## 8. Barge‑in, eco y supresión de ruido

| Tecnología | Qué es | Enlace · fecha | Local | Qué mejora |
|---|---|---|---|---|
| **GTCRN + plugin LADSPA para PipeWire** | Mejora de voz ultraligera: 48,2 K parámetros, 33 MMACs/s | github.com/Xiaobin-Rong/gtcrn · plugin LADSPA añadido el 18‑ene‑2026 (experimental, comunitario) | CPU, casi gratis | Supera a RNNoise en VCTK‑DEMAND y DNS3 (DNSMOS OVRL 2,70 frente a 2,33 sin procesar). Limpia el micrófono antes del wake word y del STT |
| **GTCRN, DPDFNet y VoxLock en sherpa-onnx** | Mejora de voz dentro de la misma librería que ya usas | github.com/k2-fsa/sherpa-onnx | CPU, ONNX | Integración en Python sin pasar por PipeWire |
| **RNNoise (noise‑suppression‑for‑voice)** | Plugin LADSPA clásico | github.com/werman/noise-suppression-for-voice · en Arch: `pacman -S noise-suppression-for-voice` | CPU | Fuente virtual «Noise Canceling source» vía `libpipewire-module-filter-chain` |
| **DeepFilterNet3** | Pista del usuario | **[no verificado]** | — | — |
| **voxturn (intención: interrupción o *backchannel*)** | Distingue una interrupción real de un «ajá» | Ver sección 2 | — | Barge‑in sin necesitar el wake word |
| **WebRTC AEC de PipeWire** (lo que usas) | — | — | — | — |

---

## 9. Verificación de hablante («que solo me obedezca a mí»)

| Tecnología | Enlace | Formato · tamaño | Notas |
|---|---|---|---|
| **sherpa-onnx `SpeakerEmbeddingExtractor` + `SpeakerEmbeddingManager`** | k2-fsa.github.io/sherpa/onnx | ONNX, CPU | `addMulti` (inscripción con varias frases), `verify(name, v, threshold)` y `search`. Bindings en Python y C/C++, sin PyTorch |
| WeSpeaker ResNet34 / ResNet34_LM | Releases `speaker-recongition-models` de sherpa-onnx | ONNX | Recomendado en un análisis comunitario (Nyxara) |
| WeSpeaker CAM++ | Ídem | ~27 MB, embedding de 256 dim | Ligero |
| NeMo TitaNet‑Small / Large | Ídem | ~20–25 MB / ~85 MB, 192 dim | Large como referencia de precisión |
| WeSpeaker ECAPA512_LM | Ejemplo de uso en Rust (rigel PR #4, nov‑2026) | ONNX, 192 dim, CC‑BY‑4.0 | Coincide con la referencia (diferencia máxima 0,000007) |
| 3D‑Speaker CAM++ / ERes2Net | sherpa-onnx | ONNX | — |
| **voxturn‑personal** | Ver sección 2 | safetensors | Fin de turno con usuario inscrito |
| **Aviso técnico (voiceprint)** | github.com/jespern/voiceprint | — | Los exports WeSpeaker de sherpa-onnx no aplican la resta de media por frames que hace el runtime de WeSpeaker. Sin ella, ese autor midió errores del 25–45 % en llamadas telefónicas. Conviene validar los umbrales con tu propia voz |

---

## 10. Herramientas y tool calling (MCP)

| Tecnología | Enlace · fecha | Local | Qué aporta |
|---|---|---|---|
| **Servidor MCP de Home Assistant** (oficial) | home-assistant.io/integrations/mcp · integrado desde HA 2025.2; interruptor en Ajustes → IA desde la 2026.10 | Red local | Domótica general por MCP |
| **ha‑mcp** (comunitario) | github.com/homeassistant-ai/ha-mcp · requiere HA ≥ 2026.11 desde el Marketplace | Local (uvx o add‑on) | Además de controlar, configura y depura automatizaciones |
| **samsung‑tv‑mcp** (Python, samsungtvws) | github.com/andresgarcia0313/samsung-tv-mcp | **Red local, sin nube** (Tizen 2016+) | 15 herramientas: Wake‑on‑LAN, teclas, apps, navegador; reemplazaría tu control propio |
| samsung‑tv‑mcp (Node 20+) | github.com/alvarengajr1/samsung-tv-mcp | Red local | Alternativa |
| SmartThings MCP | github.com/PaulaAdelKamal/samsung_smartthings-mcp · github.com/langowarny/smartthings-mcp | **Nube** (token PAT) | Rompe tu regla de 100 % local |
| **Agent Skills (Anthropic)** | github.com/anthropics/skills · especificación en agentskills.io (18‑dic‑2025) | Local (carpetas con SKILL.md + scripts) | Formato portable para que BMO guarde las herramientas que crea |

---

## 11. Interfaz (ventanita animada en Hyprland/Wayland)

| Tecnología | Enlace · versión | Notas |
|---|---|---|
| **Quickshell (Qt6/QML)** | quickshell.outfoxxed.me · 0.3.2 (8‑oct‑2026), en el repositorio `extra` de Arch | Integración nativa con Hyprland y PipeWire; QML anima de forma fluida (estados de cara, sprites, Lottie vía Qt). **Omarchy 4.0 «Quattro» (14‑ago‑2026) ya construye todo su escritorio sobre Quickshell** (depende de `quickshell-git`). BMO podría ser un plugin o overlay de *layer‑shell* que aparece al detectar el wake word, controlado por IPC o un socket desde Python |
| **gtk4‑layer‑shell** | github.com/wmww/gtk4-layer-shell · **[versión no verificada]** | Overlays con GTK4 desde Python (PyGObject); alternativa si prefieres quedarte en Python |
| **layer‑shika (Slint)** | Pista del usuario | **[no verificado]** |

---

## 12. Memoria a largo plazo

| Tecnología | Enlace · versión | Local | Qué aporta |
|---|---|---|---|
| **Mem0** | github.com/mem0ai/mem0 · SDK v2.0.0 (16‑abr‑2026, quitó el grafo); mem0ai 2.0.20 (2‑sep‑2026) | Sí (LLM y embeddings locales) | Extrae hechos de la conversación; lo más fácil de añadir. Su servidor MCP independiente quedó archivado (mar‑2026) |
| **Graphiti (Zep)** | github.com/getzep/graphiti · v0.32.1 (24‑nov‑2026) | Sí (Neo4j, FalkorDB o FalkorDBLite embebido) | Grafo bi‑temporal (sabe cuándo un hecho deja de ser verdad); incluye servidor MCP |
| **Letta** | github.com/letta-ai/letta (0.16.8) → desarrollo activo en letta‑code (v0.34.72, 27‑nov‑2026) | Sí | Agentes estilo MemGPT que editan su propia memoria y sus skills |
| **Cognee** | github.com/topoteretes/cognee · v1.6.7 (6‑nov‑2026) | Sí (un solo Postgres) | Grafo + vectores con servidor MCP |
| **Archivos markdown + Agent Skills** | — | Sí | Lo más simple y auditable para aprobación humana |
| **OpenViking, ReMe** | Pistas del usuario | **[no verificado]** | — |

*Las versiones de Mem0, Letta, Cognee y Graphiti vienen de blogs comparativos que a veces se contradicen; compruébalas en GitHub.*

---

## 13. Visión

| Tecnología | Notas |
|---|---|
| **Qwen3.5 0.8B/2B/4B** | Multimodal nativo (imagen y vídeo), en Ollama y GGUF; un solo modelo para chat, herramientas y visión |
| **LFM3‑VL‑2B** (27‑oct‑2026) | Texto, imagen y vídeo; preguntas sobre imágenes |
| **Gemma 4 E2B/E4B** | Imagen + audio |
| **Qwen3‑VL‑4B con EAGLE‑3** | OpenVINO 2026.4, CPU/GPU |
| LFM2.5‑VL, MiniCPM‑V 4.6, VisionPsy‑Nano, SmolVLM2 | Pistas del usuario **[no verificadas]** |

---

## 14. Ideas nuevas (no reemplazan nada)

| Idea | Tecnología | Estado / viabilidad local |
|---|---|---|
| **Auto‑mejora con aprobación humana** | **Darwin Gödel Machine** (Sakana + UBC; arXiv 2505.22954, v3 del 12‑mar‑2026; github.com/jennyzzt/dgm): agente que reescribe su código y guarda un archivo de variantes. Según el artículo, sube «performance on SWE-bench from 20.0% to 50.0%, and on Polyglot from 14.2% to 30.7%», y «All experiments were done with safety precautions (e.g., sandboxing, human oversight)» | Necesita LLM de nube; sirve como patrón de diseño (archivo de variantes + evaluación en sandbox + tu aprobación) |
| | **HyperAgents (Meta)** (github.com/facebookresearch/hyperagents; arXiv 2603.19461, mar‑2026): agente y meta‑agente en un solo programa editable | Licencia no comercial (CC BY‑NC‑SA 4.0). Usa modelos de frontera en la nube: Roesner y Kohno («Reflections on Trusting Trust, Revisited», arXiv 2609.17817, 15‑sep‑2026) estudian cómo envenenar los benchmarks de la DGM y de HyperAgents, que funcionan con Sonnet 4.5. No encontré evaluaciones publicadas con modelos locales |
| | **MetaAgent** (arXiv 2508.00271): agente que construye sus propias herramientas | Patrón útil para BMO |
| | GenericAgent/EvoMap, Voyager | **[no verificados]**; Voyager (2023) es el precedente clásico de biblioteca de skills en código |
| **Modo «Jarvis» realista en este hardware** | Combinar Agent Skills (SKILL.md + scripts) + un sandbox + pruebas automáticas + aprobación por voz o UI; un LLM local pequeño propone y tú apruebas | Viable hoy; la auto‑mejora autónoma estilo DGM no lo es con modelos de 2–4B |
| **Búsqueda web local** | SearXNG + MCP (comunitarios: hxvy0/searxng-mcp, con commits de dic‑2026; zatevakhin/searxng-mcp) | Sustituye a DuckDuckGo por un metabuscador propio |
| **Decisiones estructuradas** | Liquid **d1‑2B / d1‑Omni‑2B**: salidas tipadas con probabilidades calibradas en una pasada | Podría sustituir tus atajos por regex con un clasificador de intención calibrado |
| **Fine‑tuning propio** | LFM3 publica notebooks de SFT, DPO y GRPO para una sola GPU | Para tu español colombiano y tus herramientas (requiere GPU temporal) |
| **Pipeline todo‑en‑OpenVINO** | Qwen3‑ASR + LLM con MTP + Kokoro en OVMS | Una sola pila en la Iris Xe |
| **Supresión de ruido del sistema** | GTCRN LADSPA | Beneficia a todas las piezas |
| **Unificar STT y LLM** | Gemma 4 E2B o LFM3‑Audio con /v1/realtime | Experimental; mide si compensa frente a la cadena actual |

---

## Recommendations (orden sugerido)

1. **STT:** prueba `sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11` con el idioma fijado en español. Mide la latencia desde que terminas de hablar hasta tener el texto final; debería bajar de ~3 s a menos de 1 s.
2. **LLM:** actualiza Ollama (0.40.x, con Vulkan por defecto) y confirma que descarga en la iGPU. En paralelo, prueba llama-server con Vulkan y la caché del prompt de sistema y las herramientas, y Qwen3.5‑2B y LFM3‑1.7B frente a Granite 4.1 3B con tus herramientas reales. Activa MTP cuando haya GGUF con cabeza MTP para el modelo elegido.
3. **TTS:** compara Pocket TTS `spanish` (clonando tu voz objetivo) con Supertonic 3 y NeuTTS Nano Spanish antes de invertir más en el ajuste fino de Piper.
4. **Seguridad de voz:** añade un verificador con sherpa-onnx (CAM++ o ResNet34_LM) justo después del wake word y para las acciones sensibles.
5. **UI:** construye la ventanita como overlay de Quickshell/QML, nativo en Omarchy 4, y controla los estados por IPC desde Python.
6. **Memoria y Jarvis:** empieza con markdown + Agent Skills con aprobación humana, y luego Mem0 o Graphiti en local. Toma la DGM como patrón de diseño, no como software listo para usar.
7. **Evita** IPEX‑LLM, Voxtral 4B en CPU, Unmute (CUDA) y migrar a livekit‑wakeword v2 sin un plan para reentrenar.

## Caveats

- Varias cifras de rendimiento vienen de hardware muy distinto al tuyo (Apple M4, RTX 5090, DGX Spark); en un i5‑12500H con Iris Xe los resultados serán menores. Mídelo todo.
- Las mejoras de MTP dependen del hardware y de la tasa de aceptación; en equipos limitados por ancho de banda (como una iGPU que comparte RAM) la ganancia se reduce.
- Algunas versiones y fechas (Mem0, Letta, Cognee, Graphiti, LiveKit Agents, Omarchy 4) vienen de fuentes secundarias.
- Las pistas marcadas **[no verificado]** se incluyen porque pediste no filtrar; compruébalas antes de usarlas.
- Las licencias varían: LFM Open License (límite de ingresos), NeuTTS Open License (marca de agua), OpenRAIL‑M (Supertonic), CC BY‑NC‑SA (HyperAgents, no comercial).
