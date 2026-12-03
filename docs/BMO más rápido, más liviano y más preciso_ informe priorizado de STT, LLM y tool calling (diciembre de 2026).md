# BMO más rápido, más liviano y más preciso: informe priorizado (diciembre de 2026)

La mejora más grande está en el STT, no en el LLM. Si cambias whisper.cpp large-v3-turbo en la Iris Xe (≈3,1 s por frase) por **Parakeet TDT 0.6B v3 en INT8 sobre CPU (sherpa-onnx u onnx-asr)**, ese tramo debería bajar a unos pocos cientos de milisegundos. El README de groxaxo/parakeet-tdt-0.6b-v3-fastapi-openai reporta un RTF de 0,033 en un i7-12700KF, así que una frase de 2–5 s tardaría ≈0,1–0,2 s más la carga fija. Es una extrapolación, así que hay que medirla en tu equipo. El modelo de STT además ocupa ~1 GB menos. Lo segundo es dejar el LLM solo en CPU con 4 hilos fijados a los núcleos P, con un prefijo de prompt que se guarde y se recupere siempre. Lo tercero es cambiar de modelo solo si gana una evaluación propia de tool calling en español colombiano. El candidato más fuerte es Qwen3.5-4B, a costa de algo de velocidad.

## TL;DR
- **STT primero:** Parakeet TDT 0.6B v3 INT8 en CPU. En FLEURS-es tiene 3,45 % de WER según la tarjeta de NVIDIA en Hugging Face, y el README de groxaxo/parakeet-tdt-0.6b-v3-fastapi-openai reporta un RTF de 0,033 en un i7-12700KF. Debería ahorrarte ~2,5–2,9 s de los ~3,1 s actuales. El riesgo real son las frases muy cortas: en la tarjeta de solucionesft/parakeet-es en Hugging Face, el WER de frases cortas es 23,17–23,81 %, frente a 3,22 % en FLEURS. Por eso hay que validarlo con tus propios comandos antes de cambiar.
- **LLM:** quédate en CPU con 4 hilos en núcleos P, en llama.cpp `llama-server` u Ollama bien configurado. Mantén el prefijo de ~3300 tokens siempre caliente (`cache_prompt` + `--slot-save-path`) y adelgaza el prompt. Lo de "tensorfold" existe: es **TensorFold**, un motor en Zig para Metal/CUDA. **GLM-5.3-Flash es un MoE de 320B totales / 18B activos**, y en Ollama solo existe como `glm-5.3-flash:cloud`. Si "lo probaste" en Ollama, casi seguro corrió en la nube. Ninguna de las dos cosas sirve en una Iris Xe con 23 GB.
- **Precisión del tool calling:** monta un banco de 150–200 comandos etiquetados y compara granite4.1:3b con Qwen3.5-4B (y Qwen3.5-2B para velocidad), en Q4_K_M frente a Q5_K_M. Mantén el enrutador determinista por regex como primera capa y no como simple respaldo. Speculative decoding, SYCL, IPEX-LLM, ik_llama.cpp y los modelos audio→audio no valen la pena hoy en este equipo.

## Key Findings

### Tabla resumen

| Opción | Ganancia esperada | Esfuerzo (estimación propia) | Riesgo | Evidencia |
|---|---|---|---|---|
| **1. Parakeet TDT 0.6B v3 INT8 (CPU, sherpa-onnx/onnx-asr)** | STT de ≈3,1 s a ≈0,2–0,5 s. Modelo de ~640 MB (int8) frente a 1,5 GB de turbo | 4–8 h, ~80–150 líneas (envoltorio + servidor persistente) | Frases cortas y acento colombiano; posibles fallos de idioma (Parakeet es multilingüe, 25 idiomas) | RTF 0,033 en i7-12700KF (README de GitHub de groxaxo/parakeet-tdt-0.6b-v3-fastapi-openai); 12 s de audio en ~0,45 s en Ryzen 7 5700X3D (tarjeta de solucionesft/parakeet-es); WER FLEURS-es 3,45 % (tarjeta de NVIDIA en Hugging Face) |
| **2. LLM en CPU con núcleos P fijados + prefijo persistente + prompt adelgazado** | Elimina el prefill en frío de 88 s tras reinicios; latencia del turno estable; −20–40 % de TTFT si el prompt baja de 3300 a ~1500 tokens (estimación) | 3–6 h, ~50–100 líneas | Bajo; romper el prefijo (fecha u hora dentro del system prompt) invalida la caché | Documentación de llama-server (`cache_prompt`, `/slots save/restore`); según la guía de Kartikey Chauhan (carteakey.dev, 2026), incluir E-cores bajó la generación un 20–30 % (decode MoE en un equipo con GPU CUDA) |
| **3. Bake-off de modelos con banco propio (Qwen3.5-4B / 2B frente a granite4.1:3b; Q4_K_M frente a Q5_K_M)** | Qwen3.5-4B: 97,5 % en un test de 40 casos de tool calling; 67,0 % frente a 50,5 % del 2B en Luxand.\[1\]\[2\] Precisión probablemente mayor, decode ~25–35 % más lento | 6–10 h (banco + script), ~150–250 líneas | El 4B es más lento en tu CPU; Qwen3.5 es híbrido (la caché necesita checkpoints); modo de razonamiento activo por defecto | Luxand, jdhodges.com, BFCL-V4 (Qwen) |
| 4. Enrutador determinista + gramática/JSON restringido para herramientas | Atajos de 0 tokens para el 50–70 % de comandos domésticos (estimación); menos llamadas mal formadas | 4–8 h | Mantenimiento de reglas | Fine-tuning de LFM2.5-350M en smart home: 63,2 % → 96,7 % (distil labs), muestra cuánto pesa la especialización\[3\] |
| 5. TTS en streaming por frase (Piper ya persistente) | Primer audio tras la 1.ª oración, no tras toda la respuesta | 2–4 h | Prosodia entre fragmentos | Práctica estándar; sin cifra específica para tu caso |
| 6. OpenVINO GenAI Whisper turbo INT8 en la iGPU (si Parakeet falla en precisión) | ≈2,7× frente a whisper.cpp Vulkan en una Arc B390 (no trasladable 1:1 a Iris Xe)\[4\] | 6–10 h; requiere el runtime OpenCL de Intel | Driver/OpenCL en Arch; ganancia incierta en Xe-LP | Issue de Protocol: 36,4× frente a 13,6× tiempo real\[5\] |
| 7. Whisper turbo cuantizado (q5_0) + contexto de audio reducido (`-ac`) | ~40 % menos tiempo (2393 → 1371 ms en una iGPU x86);\[6\] 2,8 → 1,1 s con contexto de 10 s en un i5-12600H con OpenVINO\[7\] | 1–2 h | Pequeña pérdida de precisión, alucinaciones con `-ac` agresivo | dev.to; foro de Home Assistant |
| 8. STT en streaming (Nemotron 3.5 ASR / Moonshine streaming-es) | Parciales mientras hablas; el final llega ~1,5 s después del fin en CPU (Lunar Lake)\[8\] | 10–20 h | Para comandos cortos no supera a Parakeet offline tras VAD | Issue de live-transcribe; tarjeta de Moonshine (WER es 4,9 %)\[9\] |
| 9. Speculative decoding | 0,9–1,1× en CPU pura (otro sitio reporta 1,4–1,7× en un portátil)\[10\]\[11\] | 2–4 h | Más RAM; ganancia nula si el borrador compite por el ancho de banda | Guías de 2026; Towards Data Science |
| 10. Cuantizar el KV cache (q8_0) | Ahorro pequeño con contexto de 4–8k (decenas o centenas de MB) | 0,5 h | Pérdida de precisión en modelos pequeños | Sin cifras específicas; baja prioridad |

### Lo que la investigación cambia respecto a tus supuestos

1. **"tensorfold" existe, pero no te sirve.** Es TensorFold: sirve modelos desde un binario Zig en Apple Silicon y GPUs NVIDIA, y ejecuta kernels Metal o CUDA directamente.\[12\] Los modelos "cualificados" de su README son, por ejemplo, GLM-5.3-Flash en "Metal on two M5 Ultras" o Nemotron 3.5 en GB10 y RTX 3090.\[12\]\[13\] Curiosamente, su web dice que impulsa las recetas NVIDIA de Omarchy (tu distro), lo que explica por qué te apareció.\[14\] El ×2 del video viene de GPUs dedicadas o Apple Silicon con mucha memoria unificada y no se traslada a una iGPU Xe-LP sin CUDA. Hay muchos forks con nombres parecidos en GitHub. No instales ninguno "por si acaso".
2. **GLM-5.3-Flash no cabe aquí.** Tiene 320B parámetros totales y 18B activos, contexto de 1M, y salió el 26 de agosto de 2026.\[15\]\[16\] En Ollama la única etiqueta es `glm-5.3-flash:cloud`, que corre en los servidores de Ollama.\[17\] Según ModemGuides ("Can You Run GLM-5.3-Flash Locally?", octubre de 2026), "Below about 96GB of usable memory there is no GLM-5.3-Flash path", y según Codersera el GGUF más pequeño (UD-IQ1_S) pesa 93,1 GB. **Si te pareció mucho mejor, era la nube**, y eso viola tu restricción de "todo local". No existe una versión ≤ 4B.
3. **La iGPU no acelera el decode del LLM, como ya mediste.** Otros llegaron a lo mismo en Iris Xe: una guía concluye que para Iris Xe conviene saltarse la GPU en LLM ("no performance benefit").\[18\] Úsala, si acaso, para STT.
4. **SYCL no le gana a Vulkan en iGPU Intel.** En Panther Lake, Vulkan supera a SYCL en un 3 % en prefill y un 7 % en generación.\[19\] En una Arc B390, Vulkan procesa el prompt 2,76× más rápido.\[20\] Encima, SYCL exige el entorno oneAPI.\[21\]

## Details

### 1. Motores de inferencia del LLM

- **llama.cpp directo (`llama-server`, CPU)** es la base recomendada. Te da control explícito de la caché de prefijo (`cache_prompt`, activado por defecto), de `--cache-reuse`, del guardado y restauración de slots en disco (`--slot-save-path` + `POST /slots/0?action=save|restore`) y de la afinidad (`-C/--cpu-mask`, `-Cr/--cpu-range`, `--cpu-strict`, `-t` y `-tb` por separado).\[22\]\[23\]\[24\] Ollama usa llama.cpp por dentro, así que **no esperes más tok/s solo por cambiar de envoltorio**. Lo que ganas es control y observabilidad: `timings.cache_n` y `prompt_n` por petición te dicen si la caché funcionó.\[25\]
- **Hilos e híbridos:** llama.cpp en Linux híbrido elige por defecto los núcleos P y excluye E-cores y hermanos HT, porque "los E-cores frenan el threading en lockstep".\[26\] Tu dato (14,5 tok/s con 4 hilos frente a 6,3 con 16) lo confirma. Kartikey Chauhan, en su guía de carteakey.dev (2026) con un i5-12600K, escribe: "Including E-cores in the thread pool dragged my token generation down by 20–30%". Ojo: lo midió en decode MoE en un equipo con GPU CUDA, no con un modelo denso solo en CPU. Prueba `-t 4` para el decode y `-tb 8` (4 P + HT) para el prefill: el prefill depende del cómputo y puede aprovechar HT.
- **OpenVINO GenAI (LLM):** los resultados son mixtos en Iris Xe. Un toolkit midió Mistral 7B en OpenVINO CPU a 9,5 tok/s frente a 5,86 con Ollama (1,6×), pero Llama 3.1 8B fue más rápido en Ollama (4,50 frente a 3,4). En GPU no hubo beneficio.\[18\] OVMS tiene caché de prefijo y parser de herramientas.\[27\] Solo vale la pena si el bake-off de modelos falla y quieres exprimir el último 20–30 %.
- **ik_llama.cpp:** brilla en CPU con modelos grandes y cuantizaciones propias; por ejemplo, 2,70 → 5,05 tok/s con 70B en Xeon Broadwell.\[28\] Pero en 2026 hay un reporte de regresión: ~2× más lento en PP y ~1,5× en TG frente a mainline con un MoE de Qwen3.\[29\] Para un modelo denso de 3B ya limitado por el ancho de banda, la ganancia esperada es pequeña. Prueba opcional de una tarde.
- **IPEX-LLM y MLC-LLM:** no encontré evidencia reciente (2025–2026) de ventajas en Iris Xe frente a llama.cpp. IPEX-LLM ata el sistema a la pila oneAPI, que ya resulta más lenta que Vulkan. Prioridad baja.

### 2. Modelos ≤ 4B y tool calling

| Modelo | Tamaño Q4 | Evidencia de tool calling | Notas para BMO |
|---|---|---|---|
| granite4.1:3b (actual) | ~2 GB | BFCL v3: 60,8 (3B) frente a 68,3 (8B), según una guía de terceros; "workable for simple single-tool pipelines"\[30\] | Entrenado con el formato OpenAI de tool calls; 12 idiomas\[31\]\[32\] |
| **Qwen3.5-4B** | 2,7 GB (Q4_K_M) | 67,0 % en Luxand; 97,5 % (39/40) en el test de jdhodges; BFCL-V4 50,3\[1\]\[2\]\[33\] | 4,66B densos: decode más lento que granite (estimo ~10–11 tok/s en tu CPU); desactiva el razonamiento |
| Qwen3.5-2B | 1,3 GB | 50,5 % en Luxand; BFCL-V4 43,6\[1\]\[33\] | Más rápido; "≤2B unreliable" según otra recopilación\[34\] |
| Gemma 4 E2B / E4B | 2,8–5,3 GB | 51,1 % / 53,7 % en Luxand\[1\] | E4B se pasa de tu presupuesto de RAM con margen |
| LFM2.5-1.2B / 350M | 0,2–0,7 GB\[1\] | 350M base 63,2 % en smart home → 96,7 % con fine-tuning\[3\] | Candidato a enrutador fino-ajustado, no a cerebro general |
| Phi-4-mini (3.8B) | ~2,5 GB | "safest single pick" para tokens nativos de herramientas según una recopilación\[34\] | Español menos probado |

Hay que leer estas cifras con cuidado. Luxand, jdhodges y BFCL usan bancos distintos, mayormente en inglés y medidos en GPU o Mac, así que **no se comparan entre sí ni se trasladan a tu español colombiano**. Sirven para escoger candidatos, no para decidir.

**Cuantización y tool calling:**
- Un estudio emparejado de 19.200 casos encontró que en Mistral-Nemo a Q4_K_M se degradan 5 de 8 capacidades: "bare tool calls" bajan 21,5 puntos. A Q5_K_M y Q8_0 todas quedan cerca de cero. Qwen2.5-7B perdió solo 2 capacidades.\[35\]
- Otros trabajos de 2026 no encuentran una ventaja consistente de Q8 sobre Q4 en la recuperación de fallos de herramientas. En Qwen3.5, la diferencia BF16 frente a Q4 osciló entre −8,0 y +1,3 puntos, sin significancia.\[36\]\[37\]
- Conclusión: el efecto depende del modelo, así que **mídelo**. Q5_K_M cuesta ~15–20 % más de RAM y, por ancho de banda, un decode proporcionalmente más lento. No encontré evidencia sólida sobre IQ4 ni sobre INT4 de OpenVINO en tool calling.

### 3. Técnicas de velocidad

- **Caché de prefijo:** es lo que más importa para el LLM. Pon el system prompt, los few-shots y las herramientas en un orden fijo y byte a byte idéntico. Nada de fecha u hora arriba: van al final, en el mensaje del usuario. Guarda el slot caliente al arrancar y restáuralo en cada boot.\[38\] Así el prefill de 88 s en frío no vuelve a aparecer. Ojo: Qwen3.5 es un modelo híbrido, así que su caché no puede recortarse como una caché densa. llama-server usa "context checkpoints" (32 por slot por defecto) para reutilizarla. Si ves `cache_n` = 0 en el segundo turno, estás reprocesando todo.\[25\]
- **Reducir el prompt de ~3300 tokens:** con caché caliente, el coste por turno es solo el sufijo. Aun así, cada token del prefijo agranda el KV y la atención de cada paso de decode. Más importante: en modelos de 3B, muchas herramientas y few-shots aumentan la confusión entre herramientas. Recomiendo enviar solo las 3–6 herramientas relevantes según el enrutador, con descripciones de una línea.
- **Speculative decoding:** en CPU pura la ganancia típica es 0,9–1,1×, porque "ambos modelos compiten por el mismo ancho de banda".\[11\] Un autor midió 1,4–1,7× en tool calls y JSON en un portátil, pero sin caché las rondas de agente fueron 6 % más lentas: el 77 % del tiempo era prefill.\[10\] Si lo pruebas, empieza por la variante gratuita de n-gramas (`--spec-default`) y no con un segundo modelo.\[39\]
- **KV cache cuantizado y flash attention en Vulkan:** solo importan si mueves el LLM a la iGPU o subes mucho el contexto. Con 4–8k de contexto en CPU, el ahorro es marginal y el riesgo para la precisión no compensa.
- **Afinidad:** `taskset` o `-Cr` a los CPU lógicos de los núcleos P (compruébalo con `lscpu -e`; en Alder Lake-H suelen ser 0–7). Además, `--prio 2` para que el navegador o YouTube no te roben ciclos.\[22\]

### 4. STT (el cuello de botella)

- **Parakeet TDT 0.6B v3 (CPU, INT8):**
  - Precisión: WER en español de 3,45 % (FLEURS), 4,39 % (MLS) y 3,41 % (CoVoST), según la tarjeta de NVIDIA.\[40\]
  - Velocidad: el README de GitHub de groxaxo/parakeet-tdt-0.6b-v3-fastapi-openai da un RTF de 0,033 ("~29.7x") en un i7-12700KF con int8; ese mismo README reporta 19,45 % de WER en español con INT8 en su banco de videos de YouTube. Según la tarjeta de solucionesft/parakeet-es en Hugging Face, "on a Ryzen 7 5700X3D a 12 s clip takes ~0.45 s (int8)".
  - Hay una versión "parakeet-es" (solucionesft, en Hugging Face) que fija el decodificador al español y admite hotwords (útil para "YouTube", nombres de dispositivos o "BMO"). Sin ese bloqueo, Parakeet v3 llegó a transcribir "Dale." como "Далее." (ruso).
  - **Advertencia importante:** en la tarjeta de solucionesft/parakeet-es, el WER en 180 frases cortas es 23,81 % (es), 23,49 % (es-MX) y 23,17 % (es-ES), frente a 3,22 % en FLEURS es_419. Ese banco usa 30 frases × 9 voces sintéticas (Kokoro, Piper, Edge) y anota que las palabras sueltas muy cortas (< 0,8 s) siguen siendo difíciles para todos los modelos probados (Whisper small en español saca lo mismo). Tus comandos son justamente cortos y no hay comparación directa con Whisper turbo. Por eso la prueba A/B con tus grabaciones es obligatoria.
  - El benchmark de lenguas ibéricas de arXiv 2609.36920 ("Benchmarking Automatic Speech Recognition Tools for Iberian Languages") da a Parakeet un WER macro de 51,85 % (RTFx 151,7), "a consequence of its limited language coverage" (lenguas sin soporte, como el euskera). El español sí está cubierto.
- **Whisper turbo más rápido sin cambiar de modelo:** en un i5-12600H, pasar a OpenVINO y reducir el contexto de audio de 30 s a 10 s bajó la transcripción en español de 2,8 a 1,1–1,2 s.\[7\] Con q5_0 en una iGPU x86, el tiempo cayó de 2393 a 1371 ms.\[6\]
- **OpenVINO GenAI Whisper en GPU Intel:** 36,4× frente a 13,6× tiempo real con whisper.cpp Vulkan, en una Arc B390,\[4\] que es mucho más potente que tu Xe-LP. Necesita el driver OpenCL de Intel, porque el plugin GPU de OpenVINO no usa Level Zero.\[5\]
- **faster-whisper/CTranslate2 en CPU:** int8 es 1,6–2,7× más rápido que whisper.cpp sin cuantizar en CPU, con precisión similar.\[41\] Aun así, turbo en CPU es más lento que tu iGPU actual. No lo recomiendo.
- **Streaming:**
  - Nemotron 3.5 ASR Streaming 0.6B: FLEURS-es ~4,1–4,9 % según el tamaño de chunk. En un Core Ultra 7 258V (CPU), los parciales llegan casi en tiempo real y el resultado final ~1,5 s después de terminar de hablar, con endpointing de 800 ms y ~1 GB de RAM.\[8\]\[42\]
  - Moonshine Streaming Small-es: 123M parámetros, 4,9 % de WER (vendedor). Una prueba independiente da 8,53 % limpio y 10,45 % con ruido a 15 dB.\[9\]\[43\]
  - Para comandos de 2–4 s, un modelo offline rápido tras un buen VAD termina antes que un streaming con endpointing. El streaming solo compensa si usas los parciales para adelantar el enrutador.
- **Fin de turno (0,7 s):** si usas VAD por energía en un entorno ruidoso, cambiar a Silero VAD (incluido en sherpa-onnx) suele permitir un hangover más corto sin cortar frases. No encontré cifras específicas, así que mídelo.

### 5. Modelos de voz de extremo a extremo

LFM2.5-Audio-1.5B es audio↔audio nativo con GGUF para CPU.\[44\]\[45\] Usuarios reportan fin de turno de 400 ms y primer audio a ~450–500 ms en CPU, pero en un procesador no especificado.\[46\] Hay tres obstáculos: **solo soporta inglés**, la salida de voz en llama.cpp dependía a marzo de 2026 de un PR en borrador con un crash conocido,\[47\]\[48\] y un banco japonés de octubre de 2026 concluyó que la conversación más las herramientas son "demasiado" para el modelo.\[49\] **No es viable para BMO en español con tool calling.**

## Recommendations

**Línea base (B0):** Ollama con `num_thread=4` y `keep_alive` corregido. Antes de tocar nada, graba **60 comandos reales** con tus dos condiciones (audífonos y parlantes a 2 m, con ruido): 40 de herramientas y 20 preguntas. Guárdalos como WAV de 16 kHz y reprodúcelos siempre igual. Registra por turno: t_fin_voz, t_stt, t_primer_token, t_primer_audio, la herramienta elegida y si acertó. Reporta p50 y p90. Toda prueba se compara contra B0, no contra los 8,5 s antiguos.

### Top 1: Parakeet TDT 0.6B v3 INT8 en CPU

```bash
sudo pacman -S --needed python python-pip wget bzip2
python -m venv ~/.venvs/bmo-stt && source ~/.venvs/bmo-stt/bin/activate
pip install sherpa-onnx soundfile numpy jiwer "onnx-asr[cpu,hub]"
mkdir -p ~/models && cd ~/models
wget https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
tar xvf sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
```

Prueba (A/B contra whisper.cpp en tu corpus):
```bash
# tiempo y texto por archivo, 4 hilos en núcleos P
for f in corpus/*.wav; do
  /usr/bin/time -f "%e s %M KB" taskset -c 0-7 sherpa-onnx-offline \
    --encoder=sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/encoder.int8.onnx \
    --decoder=sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/decoder.int8.onnx \
    --joiner=sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/joiner.int8.onnx \
    --tokens=sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/tokens.txt \
    --num-threads=4 "$f"
done
```
El tiempo de CLI incluye la carga del modelo. Para la cifra real, mide en un proceso persistente (Python con `sherpa_onnx.OfflineRecognizer`, cargado una vez) y la duración de `decode_stream`. **Criterios de aceptación:** STT p50 ≤ 0,5 s; WER y, sobre todo, **acierto de herramienta de punta a punta** iguales o mejores que con Whisper en tus 60 comandos. Si el WER de frases cortas empeora, prueba parakeet-es con hotwords antes de descartarlo. Si aun así falla, pasa a Whisper turbo q5_0 con `-ac` reducido, o a OpenVINO.

### Top 2: llama-server en núcleos P con prefijo persistente y prompt adelgazado

```bash
sudo pacman -S --needed base-devel cmake git
git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
cmake -B build -DGGML_NATIVE=ON && cmake --build build -j8 --target llama-server llama-bench
lscpu -e   # confirma qué CPU lógicos son núcleos P (MAXMHZ más alto)
pip install -U "huggingface_hub[cli]"
hf download unsloth/granite-4.1-3b-GGUF --include "*Q4_K_M*" --local-dir ~/models
mkdir -p ~/.cache/bmo-kv
taskset -c 0-7 ./build/bin/llama-server -m ~/models/granite-4.1-3b-*Q4_K_M*.gguf \
  -t 4 -tb 8 --prio 2 -c 8192 -np 1 --jinja \
  --cache-reuse 256 --slot-save-path ~/.cache/bmo-kv --port 8080
# tras el primer turno (prefijo caliente):
curl -X POST "http://127.0.0.1:8080/slots/0?action=save" -H 'Content-Type: application/json' -d '{"filename":"bmo.bin"}'
# en cada arranque:
curl -X POST "http://127.0.0.1:8080/slots/0?action=restore" -H 'Content-Type: application/json' -d '{"filename":"bmo.bin"}'
```
Prueba:
- `./build/bin/llama-bench -m <gguf> -t 2,3,4,6 -p 512 -n 64` fija los hilos óptimos.
- Luego reproduce los 60 comandos contra `/v1/chat/completions` con `stream:true` y registra `timings.cache_n` (debe ser ≈ tamaño del prefijo), `prompt_n` (solo el sufijo) y `predicted_per_second`.
- Repite con el prompt adelgazado (herramientas filtradas por el enrutador, ≤ 1500 tokens).
- Criterio: TTFT p90 del LLM ≤ 1 s con caché y tasa de acierto de herramientas ≥ B0.

### Top 3: bake-off de modelos con tu banco de tool calling

```bash
hf download unsloth/Qwen3.5-4B-GGUF --include "*Q4_K_M*" "*Q5_K_M*" --local-dir ~/models   # verifica el nombre exacto del repo en Hugging Face
hf download unsloth/Qwen3.5-2B-GGUF --include "*Q4_K_M*" --local-dir ~/models
hf download unsloth/granite-4.1-3b-GGUF --include "*Q5_K_M*" --local-dir ~/models
```
Prueba:
- Banco de 150–200 frases en español colombiano (incluye ruido de STT real: pasa tus WAV por el STT elegido). Cada frase lleva la herramienta y los argumentos esperados, y un 15 % de casos "sin herramienta".
- Métricas: acierto exacto de nombre + argumentos, JSON inválido, llamadas espurias, tok/s y TTFT. Desactiva el razonamiento de Qwen3.5 en la plantilla.
- Cambia de modelo solo si gana ≥ 5 puntos de acierto sin pasar de ~2 s hasta la ejecución de la herramienta en p90. Si Q5_K_M gana a Q4_K_M en el mismo modelo, quédate con Q5.

### Lo que NO vale la pena (hoy, en este equipo)

- **TensorFold / "tensorfold":** solo Metal/CUDA cualificados; el ×2 del video viene de GPU dedicada o Apple Silicon.
- **GLM-5.3-Flash local:** 320B/18B activos; en Ollama es solo nube.\[50\]\[51\]
- **LLM en la Iris Xe (Vulkan/SYCL/OpenVINO GPU):** el decode está limitado por el ancho de banda compartido, como ya mediste. SYCL además pierde contra Vulkan y exige oneAPI.
- **IPEX-LLM y MLC-LLM:** sin evidencia reciente de ventaja en Xe-LP.
- **ik_llama.cpp:** su ganancia se concentra en modelos grandes o MoE en CPU, y hay reportes de regresión.\[29\]
- **Speculative decoding con segundo modelo:** ~1× en CPU pura y más RAM.\[11\]
- **KV cache cuantizado:** ahorro marginal con tu contexto.
- **LFM2.5-Audio y otros audio→audio:** solo inglés, salida de voz inmadura en llama.cpp y tool calling débil.\[49\]
- **faster-whisper turbo en CPU:** más lento que tu iGPU actual.

## Caveats

- **Cifras de otro hardware:**
  - RTF de Parakeet: i7-12700KF de escritorio (más núcleos P y más TDP) y Ryzen.
  - Nemotron: Lunar Lake.
  - OpenVINO Whisper: Arc B390.
  - Luxand y jdhodges: tests en GPU o Mac.
  - Ninguna cifra viene de un i5-12500H con Iris Xe; trátalas como orden de magnitud.
- Las horas y líneas de código son **estimaciones mías**, no datos publicados.
- Varias fuentes son READMEs, issues de GitHub o blogs, no benchmarks independientes revisados.
- No pude verificar el número de versión "Ollama 0.40.7" ni el estado actual de IPEX-LLM.
- El WER de Parakeet en frases cortas (23,17–23,81 % según la tarjeta de solucionesft/parakeet-es, con voces sintéticas) no tiene comparación directa con Whisper turbo; el mismo banco indica que Whisper small en español saca lo mismo en palabras muy cortas. Es el principal riesgo de la recomendación n.º 1 y la razón por la que la prueba A/B con tus propios comandos va antes de migrar.
- Presupuesto de RAM estimado tras los cambios: Parakeet int8 ~1 GB, LLM Q4 de 3–4B ~2–3 GB con KV, Piper ~0,1 GB y openWakeWord marginal. Total ≈3,5–4,5 GB, dentro de tu objetivo de < 6 GB.

## Fuentes

1. [On-Device LLM Benchmarks — Tool Calling on 30+ Open Models](https://www.luxand.com/llm-sdk/benchmarks/)
2. [I Tested 13 Local LLMs on Tool Calling](https://www.jdhodges.com/blog/local-llms-on-tool-calling-2026-pt1-local-lm/)
3. [Fine-Tuning Liquid's LFM2.5: Accurate Tool Calling at 350M Parameters](https://www.distillabs.ai/blog/fine-tuning-liquids-lfm25-accurate-tool-calling-at-350m-parameters/)
4. [Run Whisper on OpenVINO on Intel GPUs · Issue #79 · vmedvedevpro/Protocol · GitHub](https://github.com/vmedvedevpro/Protocol/issues/79)
5. [Run Whisper through OpenVINO on Intel GPUs on Linux by vmedvedevpro · Pull Request #182 · vmedvedevpro/Protocol · GitHub](https://github.com/vmedvedevpro/Protocol/pull/182)
6. [Whisper turbo vs. medium on Arm and CUDA: The Faster Model Still Flipped Between CPU and GPU - DEV Community](https://dev.to/maruhana/whisper-turbo-vs-medium-on-arm-and-cuda-the-faster-model-still-flipped-between-cpu-and-gpu-5g59)
7. [Improve whisper performance on intel hardware - Page 2 - Voice Assistant - Home Assistant Community](https://community.home-assistant.io/t/improve-whisper-performance-on-intel-hardware/699427?page=2)
8. [Measure streaming ASR and diarization speed on the laptop · Issue #13 · gdevenyi/RabbleFish](https://github.com/gdevenyi/live-transcribe-translate/issues/13)
9. [moonshine/docs/models/available-models.md at main · moonshine-ai/moonshine · GitHub](https://github.com/moonshine-ai/moonshine/blob/main/docs/models/available-models.md)
10. [Agent Steps Spent 77% of Their Time in Prefill, So Speculative Decoding Made Them Slower](https://towardsdatascience.com/speculative-decoding-makes-tool-calls-faster-agents-need-a-cache/)
11. [Speculative Decoding: How Local AI Gets Faster (2026 Guide)](https://hussain-nazary.github.io/speculative-decoding.html)
12. [GitHub - mweinbach/TensorFold: LLM Inference Engine for Metal and CUDA. · GitHub](https://github.com/mweinbach/TensorFold)
13. [GitHub - hikarioyama/TensorFold: LLM Inference Engine for Metal, CUDA and Vulkan. · GitHub](https://github.com/hikarioyama/TensorFold)
14. [TensorFold](https://tensorfold.dev/)
15. [GLM 5.3 Flash by Z.ai](https://www.modular.com/models/glm-5-3-flash)
16. [GLM 5.3 Flash - API Pricing & Benchmarks](https://openrouter.ai/z-ai/glm-5.3-flash)
17. [How to Run GLM-5.3-Flash Locally - Atomic Chat](https://atomic.chat/blog/guides/how-to-run-glm-5-3-flash-locally)
18. [GitHub - SteveLeve/intel-gpu-llm-inference · GitHub](https://github.com/SteveLeve/intel-gpu-llm-inference)
19. [Benchmarking llama.cpp Backends on Intel Panther Lake: Vulkan vs SYCL vs OpenVINO vs CPU](https://grigio.org/benchmarking-llama-cpp-backends-on-intel-panther-lake-vulkan-vs-sycl-vs-openvino-vs-cpu/)
20. [llama.cpp 1.0 + Qwen3.8-27B: Vulkan vs SYCL on Intel Arc B390](https://grigio.org/llama-cpp-1-0-qwen3-8-27b-vulkan-vs-sycl-on-intel-arc-b390/)
21. [Running Local LLMs on Intel Arc GPUs: A Comparative Benchmark of 4 Backends and the OpenVINO Pitfall](https://zenn.dev/eyeofjapetus/articles/015908f77349ca?locale=en)
22. [llama.cpp/tools/cli/README.md at master · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/blob/master/tools/cli/README.md)
23. [llama.cpp/tools/server/README.md at master · ggml-org/llama.cpp · GitHub](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
24. [Why llama.cpp Reprocesses the Whole Prompt After a Tool Call and How to Keep the KV Cache Warm - Vincent Schmalbach](https://www.vincentschmalbach.com/why-llamacpp-reprocesses-the-whole-prompt-after-every-tool-call-and-how-to-keep-the-kv-cache-warm/)
25. [llama-server Keeps Reprocessing the Whole Prompt on Hybrid and SWA Models - Big Iron](https://www.bigiron.cc/guides/llama-server-keeps-reprocessing-the-whole-prompt-on-hybrid-and-swa-models)
26. [num\_thread & llama.cpp --threads: How Many? · AI Atlas](https://ai.ozdemir.be/terms/num-thread)
27. [GitHub - pondahai/openvino\_llm\_project: Qwen3.8-27B INT4 on Intel Iris Xe with OpenVINO: OpenAI-compatible server with tool calling, chunked prefill and Streamlit GUI · GitHub](https://github.com/pondahai/openvino_llm_project)
28. [CPU-Only LLMs 2026: Real tok/s, Best Models & a 70B Dual-Xeon Build](https://insiderllm.com/guides/cpu-only-llms-what-actually-works/)
29. [Performance Regression: ik\_llama.cpp significantly slower than mainline llama.cpp for PP and TG on Qwen3 MoE (IQ4\_XS, CPU-MoE) · Issue #1699 · ikawrakow/ik\_llama.cpp · GitHub](https://github.com/ikawrakow/ik_llama.cpp/issues/1699)
30. [Run IBM Granite 4.1 Locally: 3B, 8B, and 30B Setup Guide](https://tinyweights.dev/posts/run-ibm-granite-4-1-locally/)
31. [Granite formatter: adopt the OpenAI tool-call format, so adapter functions accept conversations with tool calls · Issue #1874 · generative-computing/mellea · GitHub](https://github.com/generative-computing/mellea/issues/1874)
32. [Granite 4.1 3B Instruct — specs, VRAM, benchmarks (3B)](https://bestllmfor.com/catalog/granite41-3b/)
33. [Best Small Language Models (2026): SLMs Compared by Task](https://vdf.ai/blog/best-small-language-models/)
34. [Local LLM Agent-Capability — Tool-Calling Reliability by Model (BFCL 2026)](https://d-central.tech/local-llm-agent-capability/)
35. [Q4\_K\_M or Q5\_K\_M for agents? 19,200 paired results on what quantization does to tool calls](https://huggingface.co/blog/pbhappliedsystems/q4-k-m-vs-q5-k-m-for-agents)
36. [Quantization Effects on Tool-Failure Recovery Vary Across Prompts and Evaluation Designs](https://arxiv.org/pdf/2610.07781)
37. [Evaluating Local Language Model Agents for Data Engineering: An Empirical Software Engineering Study of Mobility Workflows](https://arxiv.org/pdf/2610.11482)
38. [Fix llama-server 'Forcing Full Prompt Re-processing'](https://7minai.com/how-to-fix-llama-server-kv-cache-reuse/)
39. [Speculative Decoding in llama.cpp: MTP, Drafts, N-Grams](https://leanopstech.com/blog/speculative-decoding-local-llm/)
40. [nvidia/parakeet-tdt-0.6b-v3 · Hugging Face](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)
41. [\[eval\] Vulkan ASR backend for AMD / Intel iGPUs: accuracy and speed vs faster-whisper CPU · Issue #1753 · sunososobro-hub/tinglongwu · GitHub](https://github.com/sunososobro-hub/tinglongwu/issues/1753)
42. [nemotron-3.5-asr-streaming-0.6b — AI Model Details](https://theapplied.co/models/nvidia-nemotron-3-5-asr-streaming-0-6b)
43. [GitHub - JacobTheJacobs/stt-models · GitHub](https://github.com/JacobTheJacobs/stt-models)
44. [LFM2.5-Audio-1.5B](https://paperswithcode.co/paper/133413)
45. [README.md · LiquidAI/LFM2.5-Audio-1.5B at main](https://huggingface.co/LiquidAI/LFM2.5-Audio-1.5B/blob/main/README.md)
46. [feat(engine): omni audio-output LLMs in the cascade + LFM2.5-Audio provider (#75) by kadirnar · Pull Request #106 · kadirnar/voice-agent-next · GitHub](https://github.com/kadirnar/voice-agent-next/pull/106)
47. [LFM2.5-Audio-1.5B - Liquid AI Docs](https://docs.liquid.ai/lfm/models/lfm25-audio-1.5b)
48. [Support for LFM2-Audio-1.5B · ggml-org llama.cpp · Discussion #16384 · GitHub](https://github.com/ggml-org/llama.cpp/discussions/16384)
49. [GitHub - o0-sheeefk-0o/LFM-Audio-Test: Testing and benching the lfm2.5-audio-1.5B-JP · GitHub](https://github.com/o0-sheeefk-0o/LFM-Audio-Test)
50. [Ollama Cloud Launches Instant Serving for GLM-5.3-Flash with One-Line Terminal Setup — AICoder](https://aicoder.com/news/news-20260828-ollama-cloud-glm-5-3-flash-instant-serving)
51. [Tags · glm-5.3-flash](https://ollama.com/library/glm-5.3-flash/tags)
