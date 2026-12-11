> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# Continuación del plan de la noche (2026-12-03), para Sonnet 5.5

Lo ejecuta Sonnet con poco presupuesto de tokens. **Avanzar en orden y parar cuando se acabe**: cada
paso deja la rama en buen estado (tests verdes y commit). Siguen valiendo las reglas de
`docs/superpowers/PLAN-NOCHE-2026-12-03.md`: rama `feature/bmo-noche-2026-12-03`, nada de push, ni
micrófono, ni arrancar BMO; lo nuevo, apagado en `DEFAULT_CONFIG`; código y commits en español.

## Reglas para ahorrar tokens (obligatorias)

- **Nada de subagentes** (`Agent`) ni de búsquedas web.
- No leer archivos enteros: `grep -n` y luego `Read` con `offset`/`limit`. `agent.py` tiene 1820
  líneas: **nunca leerlo completo**.
- Benchmarks y tests con la salida a un archivo en `$CLAUDE_JOB_DIR/tmp`, y mirar solo `tail`.
- Antes de cada commit: `./venv/bin/python -m pytest tests -q 2>&1 | tail -1` y
  `./venv/bin/python check_tools.py >/dev/null && echo ok`.
- Al terminar cada paso, añadir una línea a la sección «Continuación (Sonnet)» del final de
  `docs/superpowers/REPORTE-NOCHE-2026-12-03.md`, con los números si los hay. Esa línea va en el mismo
  commit que el paso.
- Fin de cada mensaje de commit: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

---

## Paso 1: guardar la investigación (cierra el bloque R)

1. Crear `docs/investigacion/claude-research-2026-12-03.md` con el texto **literal** del catálogo
   que el usuario pegó en la conversación («Catálogo 2025–2026 de tecnologías para mejorar BMO…»).
   Es la investigación de Claude Research.
2. Crear `docs/investigacion/tecnologias-2026-12-03.md` corto (≤ 40 líneas), sin buscar nada nuevo,
   con dos cosas:
   - un enlace al archivo anterior, indicado como fuente principal;
   - **qué ya se midió en este repo**, para cruzarlo con el catálogo. Parakeet (WER 0,171 frente a
     0,084 de whisper, `benchmarks/results/stt_corpus.md`): el catálogo propone Nemotron 3.5 Streaming
     sobre el mismo sherpa-onnx, y **hay que medirlo con el mismo corpus antes de creerle**. Vulkan en
     Ollama solo gana en frío (`benchmarks/results/llm_vulkan.md`).
   - Añadir: «Piezas del inventario sin cubrir en el catálogo: búsqueda web (solo SearXNG), cámara
     (OpenCV), arranque y empaquetado (systemd --user, uv)».
3. Commit: `docs: investigación de tecnologías (Claude Research) y cruce con lo medido`.

## Paso 2: mensaje claro si falta el modelo de visión (bloque 3)

Hoy `vision_model: "moondream"` no está instalado y la cámara falla con `model 'moondream' not found`.
1. `grep -n "def check_tool_support_at_startup" -A30 agent.py` para ver cómo se revisa el modelo de
   texto al arrancar.
2. Crear `llm/modelos.py` con una función pura
   `modelo_instalado(nombre: str, instalados: list[str]) -> bool`. Debe aceptar `moondream` frente a
   `moondream:latest` y un tag exacto (`granite4.1:3b`).
3. Test `tests/test_modelos.py`: con tag, sin tag, `:latest`, ausente.
4. En `agent.py`, al arrancar (junto a `check_tool_support_at_startup`): `ollama.list()` dentro de un
   `try` (si Ollama falla, no hacer nada). Si falta `VISION_MODEL`, imprimir
   `[VISION] El modelo de visión '<nombre>' no está instalado: la cámara no funcionará. Instálalo con: ollama pull <nombre>`.
5. En el camino de la cámara (`grep -n "model_to_use = VISION_MODEL" agent.py`): si la llamada falla
   con «not found», decir con `SAY::` «No tengo instalado el modelo para ver. Pídele a tu humano que
   instale <nombre>.» en vez del error crudo. Mantener el cambio mínimo y sin ramas nuevas en otros
   flujos.
6. Commit: `fix(vision): aviso claro si falta el modelo de visión, al arrancar y al usar la cámara`.

## Paso 3: `benchmarks/analizar_logs.py` (bloques 3 y 5c)

Entrada: uno o varios `logs/*.log`. **Solo lectura.** Formatos reales:
`[LAT] {"fin_habla": 0, "fin_turno": 352, "ruta": "llm", "stt_listo": 3779, "llm_primer_token": 5763, "tts_primer_audio": 4433}`,
y las etiquetas `[WAKE]`, `[STATE]`, `[SHORTCUT]`, `[TOOLS]`, `[GUARDA]`, `[STT]`, `[TIMING]`. Para ver
cómo se registra la transcripción: `grep -n "Heard\|Escuch\|Transcri" logs/*.log | head`.
1. Funciones puras en el script: `parsear_linea(linea) -> dict | None` y
   `resumir(lineas) -> dict`, que cuente turnos, rutas, tools, errores, p50/p90 de cada campo de
   `[LAT]` y transcripciones sospechosas.
2. «Sospechosa»: termina en una frase de la lista de alucinaciones (paso 4), tiene ≤ 3 palabras sin
   un verbo de comando conocido, o repite la misma palabra 3 veces o más («¿Qué? ¿Qué? ¿Qué?»).
3. Salida en markdown por stdout, con una sección «Propuestas» (bloque 5c): frases sospechosas
   repetidas y tools que fallaron, listadas sin aplicar nada.
4. Test `tests/test_analizar_logs.py` con 6–8 líneas sintéticas (sin datos reales del usuario).
5. Correr con los logs reales, guardar en `$CLAUDE_JOB_DIR/tmp` y **resumir en el reporte sin
   copiar frases del usuario de más** (los logs son privados; no commitear la salida).
6. Commit: `feat(bench): analizar_logs.py resume los logs de BMO y marca transcripciones sospechosas`.

## Paso 4: un solo filtro de alucinaciones, más fuerte (bloque 3)

Hoy hay **dos listas duplicadas**: `audio/stt_whisper.py:40` (`WHISPER_HALLUCINATIONS`) y
`agent.py:904` (`BotGUI._WHISPER_HALLUCINATIONS`, usada por `_is_junk_transcription`). Unificarlas:
1. Crear `core/alucinaciones.py` con la lista única (unión de las dos, normalizada sin tildes ni
   signos) y `es_alucinacion(texto: str) -> bool`. Añadir las frases vistas en los logs: «cuáles son
   las que se han hecho», «all right», «qué qué qué», «gracias», «subtítulos realizados por…» y las
   repeticiones de una palabra (3 veces o más).
2. `agent.py` y `audio/stt_whisper.py` importan de ahí. Borrar las dos listas viejas, sin dejar alias.
3. Tests en `tests/test_alucinaciones.py`. **Obligatorio:** ninguna de las 50 frases de
   `benchmarks/corpus/corpus.csv` (columna `texto`) puede marcarse. Hacer un test que las recorra
   todas.
4. **No hacer** el filtro por «poca voz según Silero» esta vez: necesita el audio en
   `_is_junk_transcription` y es un cambio de flujo. Anotarlo en el reporte como siguiente paso.
5. Commit: `refactor(stt): un solo filtro de alucinaciones en core/alucinaciones.py, con frases vistas en los logs`.

## Paso 5: medir de qué está hecho el prompt (bloque 4, solo medición)

1. Script `benchmarks/medir_prompt.py`: carga `agent` igual que `benchmarks/benchmark_llm_ttft.py`
   (`cargar_agente`, con `RAIZ` en `sys.path`). Pide a Ollama
   `/api/chat` con `granite4.1:3b`, `stream: false`, `options: {"num_predict": 1}` y
   `keep_alive: "5m"`, y lee `prompt_eval_count` en cuatro configuraciones: solo system; system +
   few-shots (`TOOL_FEW_SHOT`); system + tools (`TOOLS`); las tres juntas. La diferencia entre ellas
   da los tokens de cada parte.
2. Imprimir una tabla markdown y guardarla en `benchmarks/results/prompt_tokens.md`.
3. Commit: `bench: tokens del prompt por parte (system, few-shots, tools)`.

## Paso 6: prompt compacto detrás de `"prompt_compacto": false` (bloque 4)

Solo si el paso 5 terminó.
1. `grep -n "prompt_compacto\|def build_system_prompt" -A35 agent.py` y leer `llm/prompts.py` (121
   líneas). Diseñar la versión compacta **en `llm/prompts.py`** (`BASE_SYSTEM_PROMPT_COMPACTO`,
   `TOOL_FEW_SHOT_COMPACTO`): system en ≤ 1/3 de su largo y 2–3 few-shots. Para recortar las
   descripciones de tools, `build_system_prompt` usará la primera frase de cada `description`.
2. Clave `"prompt_compacto": False` en `DEFAULT_CONFIG`, con un comentario. Elegir la variante en
   **un solo lugar** (donde se arma `SYSTEM_PROMPT`), no con `if` repartidos.
3. Medir las dos variantes:
   - `benchmark_tools.py --repeats 5 granite4.1:3b`. Para la variante compacta, poner
     temporalmente `"prompt_compacto": true` en `config.json` y **revertirlo** después, o mejor
     aceptar una variable de entorno en el benchmark.
   - `benchmark_llm_ttft.py --etiqueta compacto`.
   Guardar en `benchmarks/results/prompt_compacto.md`.
4. Regla: **si la fidelidad baja**, quitar el código y dejar solo el reporte con los números. Si no
   baja y es más rápido, dejarlo apagado y documentarlo.
5. Commit: `feat(llm): prompt compacto opcional (prompt_compacto), con medición`, o
   `bench: prompt compacto descartado (baja la fidelidad)`.

## Paso 7: memoria de largo plazo (bloque 5a), solo si sobra presupuesto

1. `tools/mis_tools/memoria_larga.py` con `@tool` y tres tools: `recordar(dato)`, `que_sabes_de_mi()`
   y `olvidar(dato)`. Guardan en `memoria_larga.json` (añadirlo a `.gitignore`). Si
   `memoria_larga: false`, los handlers responden «La memoria larga está apagada».
2. Frases-atajo: «recuerda que {dato}», «qué sabes de mí», «olvida que {dato}».
3. Inyectar al LLM: si la clave está encendida, ≤ 10 datos, en una línea al final del system prompt.
4. Tests con un archivo temporal (`tmp_path`) y `check_tools.py "recuerda que mi hermana se llama Ana"`.
5. Commit: `feat(memoria): recordar/que_sabes_de_mi/olvidar detrás de memoria_larga`.

## Paso 8: cierre (siempre, aunque se paren antes)

- Completar en el reporte qué pasos se hicieron y cuáles no. En el ESTADO, una línea que apunte a este
  plan como el siguiente punto de partida.
- Commit: `docs: reporte actualizado tras la continuación`.

## Fuera de alcance (anotado para otra sesión)

- Revisión de código de la rama `main...feature/bmo-tiempo-real` (bloque 2): pide mucha lectura.
- Tools propuestos por BMO con aprobación (bloque 5b).
- Probar Nemotron 3.5 Streaming, Pocket TTS, Qwen3.5-2B y LFM3-1.7B (catálogo de Claude Research):
  pide descargas y decisión del usuario.
