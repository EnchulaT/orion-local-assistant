# Elección de tool en español: granite frente a Ternary Bonsai 2, con y sin router (2026-12-11)

`benchmarks/benchmark_eleccion_tools.py`, llama-server `c1d3746` en CPU (`-ngl 0`, 12 hilos), prompt compacto
con 38 tools. 69 casos: 15 de `benchmark_tools.py` + 54 frases reales de los logs etiquetadas a mano
(privadas, en `benchmarks/privado/`), 18 sin tool. «completo» = todas las tools con el prefijo en caché;
«router k» = solo las k tools de `llm/router.py` (el prompt cambia en cada turno, se reprocesa).
Latencia = hasta el primer texto o el tool call completo. RAM = pico (VmHWM) de llama-server.

| modelo y modo | acierto | con tool | sin tool | latencia mediana / p90 | tokens procesados por turno | gen tok/s | cargar | RAM pico |
|---|---|---|---|---|---|---|---|---|
| Ternary-Bonsai-2-2B-Q2_0, completo | 53/69 (77%) | 36/51 | 17/18 | 1.46 s / 6.39 s | 21 | 28.4 | 1.0 s | 440 MB (anón 392 + archivo 47) |
| Ternary-Bonsai-2-2B-Q2_0, router k=5 | 49/69 (71%) | 32/51 | 17/18 | 5.30 s / 6.37 s | 1265 | 31.6 | 0.8 s | 1447 MB (anón 1405 + archivo 42) |
| Ternary-Bonsai-2-4B-Q2_0, completo | 46/69 (67%) | 30/51 | 16/18 | 2.48 s / 5.12 s | 21 | 10.6 | 1.6 s | 684 MB (anón 642 + archivo 42) |
| Ternary-Bonsai-2-4B-Q2_0, router k=5 | 44/69 (64%) | 28/51 | 16/18 | 12.07 s / 15.32 s | 1265 | 12.3 | 1.4 s | 1588 MB (anón 1536 + archivo 42) |
| granite4.1:3b, completo | 56/69 (81%) | 44/51 | 12/18 | 2.59 s / 4.11 s | 15 | 10.2 | 1.4 s | 760 MB (anón 718 + archivo 42) |
| granite4.1:3b, router k=5 | 57/69 (83%) | 41/51 | 16/18 | 8.89 s / 11.39 s | 1072 | 13.1 | 1.4 s | 1779 MB (anón 1255 + archivo 40) |
| granite4.1:3b, router k=3 | 53/69 (77%) | 42/51 | 11/18 | 7.76 s / 8.94 s | 902 | 13.1 | 1.9 s | 1778 MB (anón 1675 + archivo 41) |

| LFM2.5-1.2B-Instruct-Q4_, completo | 46/69 (67%) | 29/51 | 17/18 | 1.68 s / 2.12 s | 505 | 33.9 | 0.6 s | 208 MB (anón 166 + archivo 42) |
| LiquidAI_LFM2.5-2.6B-Q4_, completo | 44/69 (64%) | 28/51 | 16/18 | 5.94 s / 6.25 s | 506 | 17.2 | 1.1 s | 292 MB (anón 246 + archivo 46) |
GGUF: granite = blob de Ollama (Q4_K_M, 2,1 GB); Bonsai = `prism-ml/Ternary-Bonsai-2-{2B,4B}-gguf`, Q2_0
(0,55 y 1,21 GB, en `models/llm/`, sha256 verificado), con `enable_thinking: false`.

- **granite completo sigue siendo el mejor en acierto con tool** (44/51). Bonsai 2B acierta menos
  con tool (36/51) pero mejor «sin tool» (17/18), genera a 28 tok/s (2,8×) y usa 440 MB.
- **Bonsai 4B sale peor que el 2B** (30/51 con tool, 10,6 tok/s): en Q2_0 aquí no compensa.
- **El router como filtro no ayuda:** k=5 sube 2 puntos en granite pero la latencia va de 2,6 a 8,9 s
  (se pierde la caché del prefijo y la RAM pico se duplica); con k=3 pierde acierto. En Bonsai 2B baja 6 puntos.
- RAM pico con todas las tools: granite 760 MB, Bonsai 2B 440 MB, Bonsai 4B 684 MB (más la caché del
  prompt en disco, ~300 MB por archivo).
- **LFM2.5** (Q4_K_M, `models/llm/`): el 1.2B es el más liviano (208 MB, 34 tok/s) pero acierta menos con
  tool (29/51); el 2.6B no mejora (28/51) y es más lento. Los dos reprocesan ~505 tokens por turno
  (arquitectura híbrida: llama-server no reusa todo el prefijo), así que la caché les sirve menos.

## Router afinado: FunctionGemma 270M (Kaggle, 2026-12-12)

Entrenado con 3204 frases **sintéticas** (`router_bmo/generar_datos.py`; ninguna real) en una T4, 2 épocas,
~9 min (`router_bmo/kaggle.sh`). GGUF Q8_0 de 300 MB en `models/llm/router-bmo-q8_0.gguf`. Validación
sintética: 99,4 %. Evaluado aquí con las mismas 69 frases (54 reales que nunca vio):

| modelo y modo | acierto | con tool | sin tool | latencia mediana / p90 | tokens procesados por turno | gen tok/s | cargar | RAM pico |
|---|---|---|---|---|---|---|---|---|
| router FunctionGemma 270M solo | 63/69 (91%) | 49/51 | 14/18 | 0.31 s / 0.47 s | – | – | 1.0 s | 223 MB (anón 175 + archivo 48) |
| Ternary-Bonsai-2-2B-Q2_0, fg-llm | 57/69 (83%) | 41/51 | 16/18 | 1.32 s / 2.36 s | 21 | 30.1 | 1.0 s | 592 MB (los dos servidores) |
| granite4.1:3b, fg-llm | 56/69 (81%) | 42/51 | 14/18 | 2.76 s / 4.10 s | 15 | 10.6 | 1.7 s | 967 MB (los dos servidores) |

(«fg-llm»: el router decide si hay tool y el LLM, con `tool_choice` required/none, elige cuál.)

- **El router solo es lo mejor medido:** 49/51 eligiendo tool (granite 44, Bonsai 2B 36) en 0,3 s.
- **Sus argumentos aún no son fiables en números:** «diez minutos» → 900 s, «Baltazar» → «Bartholomew»,
  un `calculate` inventado ante una pregunta de charla. Los textos libres (búsquedas, recordatorios) salen bien.
- Falla 4/18 de charla (las manda a una tool: «para esta hora…» → get_time).
- Siguiente: router elige la tool + argumentos numéricos con las reglas de español que ya tiene BMO
  (`core/recordatorios`, atajos) o con el LLM; más frases de charla y de números en los datos sintéticos.

## Router reentrenado con frases reales (2026-12-11)

Datos: 3960 sintéticos + 152 frases reales de los logs (×3, solo train; privadas) y más charla.
Validación en Kaggle: 99,7 % tool, 99,0 % tool + args. Mismas 69 frases de evaluación (nunca entrenadas):

| router | total | con tool | charla | latencia media / p90 | RAM |
|---|---|---|---|---|---|
| anterior (solo sintéticos) | 63/69 (91%) | 49/51 | 14/18 | 0,34 s / 0,47 s | 196 MB |
| **nuevo (con frases reales)** | **64/69 (93%)** | 46/51 | **18/18** | 0,33 s / 0,53 s | 196 MB |

Fallos del nuevo: «canción de Shakira en YouTube» → sin tool; «subir WhatsApp» → subir_volumen
(no existe, pasa al LLM); «busca los tres mejores chistes en internet» → contar_chiste; «podrías ver
qué hora es» → capture_image; «borra el recordatorio…» → recordatorio (no existe, pasa al LLM).
La charla ya no dispara tools. Copia del anterior: `models/llm/router-bmo-q8_0.anterior.gguf`.
