# Reporte de la noche (2026-12-03)

Rama `feature/bmo-noche-2026-12-03` (sale de `feature/bmo-tiempo-real`). Sin `git push`. No se usó el
micrófono ni los parlantes, y BMO no se arrancó.

**La sesión se cortó pronto por presupuesto de tokens.** Lancé tres subagentes de investigación y el
usuario los detuvo porque consumían mucho. Después avisó que quedaba el 20 % de la sesión. Se hicieron
el bloque 0, el bloque 1 y una tarea del bloque 2. El resto queda para otra sesión (ver al final).

## Qué cambió (commits)

1. `487f8d4`: `benchmark_llm_ttft.py` fallaba (`No module named 'tools'`) porque no añadía la raíz del
   repo a `sys.path`. Ya funciona. Incluye los resultados del STT y del LLM en CPU.
2. Benchmark del LLM con Vulkan (`benchmarks/results/llm_vulkan.md`).
3. `aba2221`: `tests/test_turn.py` mide la llamada más rápida de 10 en vez de la media, así que ya no
   falla con la CPU ocupada. Sigue detectando un modelo equivocado, que nunca bajaría de 100 ms.

Tests: 90 pasan; `check_tools.py` también.

## Qué se midió

### STT: whisper frente a Parakeet (50 frases del corpus)

| tipo | whisper WER | Parakeet WER | whisper latencia | Parakeet latencia |
|---|---|---|---|---|
| comando (20) | 0,156 | 0,233 | 3,78 s | 0,16 s |
| pausa (10) | 0,080 | 0,100 | 3,52 s | 0,27 s |
| pregunta (15) | 0,018 | 0,160 | 4,13 s | 0,24 s |
| tv (5) | 0,000 | 0,100 | 3,41 s | 0,18 s |
| **total** | **0,084** | **0,171** | **3,80 s** | **0,21 s** |

- Parakeet es **18 veces más rápido** (ahorra unos 3,6 s por turno), pero **duplica los errores**.
- Fallos graves de Parakeet: **2 frases sin texto** («¿por qué el cielo es azul?», «capital de
  Australia…») y comandos rotos: «Habrá Spotify», «Ahora Spotify», «Combat Bunny en YouTube».
- Whisper tiene la ventaja del `stt_initial_prompt`, que incluye esos mismos comandos. Parakeet no
  tiene prompt.
- Los dos fallan en «abre univalle» y en «dime la hora» (los dos oyen «dímela ahora»).
- **Recomendación:** dejar whisper (`stt_engine` no se tocó). Parakeet solo valdría con una
  corrección posterior de comandos (por ejemplo, ajuste difuso contra las frases-atajo), y eso habría
  que diseñarlo y medirlo. Las transcripciones frase por frase se pueden regenerar con el mismo comando
  (salen por stderr).

### LLM: CPU frente a Vulkan (granite4.1:3b, prompt real de 3274 tokens)

| | CPU | Vulkan (instancia aparte, `ollama ps`: 100 % GPU) |
|---|---|---|
| Primer token en frío (modelo recién cargado) | 62,2 s | **31,6 s** |
| Primer token con caché, respuesta abierta | 161 ms | 164 ms |
| Primer token con caché, tool | 1558 ms | 1731 ms |
| Generación (tok/s) | 8,8–9,8 | 8,4–8,9 |

- Vulkan solo gana en frío (el doble de rápido). Con la caché caliente, que es el uso normal con
  `keep_alive` infinito, va igual o algo peor. Como no gana en tok/s, **no se tocó el README**, según
  el plan.
- Confirma lo del 2026-12-02: la palanca es el tamaño del prompt (bloque 4, sin hacer).

## Qué tienes que decidir o probar, en orden

1. **STT:** ¿seguimos con whisper? Es mi recomendación. Si quieres probar Parakeet:
   `"stt_engine": "parakeet"` en `config.json` y una sesión corta de comandos.
2. **Vulkan:** solo ayuda al arrancar en frío (unos 30 s menos la primera vez). Si te importa:
   `OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1 ollama serve`.
3. Revisar y fusionar esta rama: `git log --oneline feature/bmo-tiempo-real..feature/bmo-noche-2026-12-03`.

## Qué no se hizo y por qué (falta de presupuesto de tokens)

- **Bloque R (investigación de tecnologías):** los subagentes se detuvieron a pedido del usuario. No
  hay documento. Próxima vez: hacerla en línea con pocas búsquedas, o con Claude Research
  (`docs/investigacion/PROMPT-claude-research.md`, resultado esperado en
  `docs/investigacion/claude-research-2026-12-03.md`).
- **Bloque 2 (revisión de código de la rama):** sin hacer, salvo el test de latencia. Bug encontrado
  de paso: el de `benchmark_llm_ttft.py`, arreglado.
- **Bloque 3:** sin hacer: `analizar_logs.py`, filtro de alucinaciones, mensaje claro si falta
  `moondream` y tiempos de `deep_research`.
- **Bloque 4 (prompt compacto):** sin hacer. Es la palanca más grande de velocidad del LLM.
- **Bloque 5 (memoria larga, tools propuestos, automejora):** sin hacer.

Sugerencia para la próxima sesión, de mayor a menor impacto: bloque 4, luego bloque 3, luego bloque 2.

## Continuación (Sonnet)

Plan: `docs/superpowers/plans/2026-12-03-continuacion-sonnet.md`. Avance:
- Paso 1 (investigación guardada en `docs/investigacion/`): hecho.
- Paso 2 (aviso si falta el modelo de visión, `llm/modelos.py`): hecho; al arrancar imprime `[VISION] ...`.
- Paso 3 (`benchmarks/analizar_logs.py`): hecho. Sobre los 4 logs reales: 42 turnos con `[LAT]` (casi todos ruta `llm`) y varias transcripciones sospechosas, sobre todo «¿Cuáles son las que se han hecho?» (4 veces, también en logs de otras sesiones). La salida no se commitea (contiene lo que dices).
- Paso 4 (`core/alucinaciones.py`): hecho. Una sola lista en vez de dos (agent.py y stt_whisper.py; la de antes comparaba sin espacios y nunca casaba frases de varias palabras). 0 de 50 frases del corpus rechazadas (test). Pendiente: filtro por «poca voz según Silero», que necesita el audio en `_is_junk_transcription` (cambio de flujo).
- Paso 5 (`benchmarks/medir_prompt.py`): hecho. Prompt de 3257 tokens: **schemas de tools 1944 (60 %)**, system 1012 (31 %), few-shots 296 (9 %). La palanca está en acortar las descripciones de los tools, no en los few-shots.
- Paso 6 (prompt compacto, `"prompt_compacto": false`): hecho, apagado. Resultados en `benchmarks/results/prompt_compacto.md`: 3257 a 2149 tokens (-34 %), fidelidad 93 % a 100 % (15 casos x5), 8,8-9,8 a 10,4-11,3 tok/s. Para encenderlo: `"prompt_compacto": true` en config.json y probar con voz. Además `benchmark_tools.py` tampoco encontraba los módulos del repo (arreglado).
- Paso 7 (memoria de largo plazo, `"memoria_larga": false`): hecho. Con la clave en false los tools ni se registran (no gastan tokens del prompt). Con true: «recuerda que…», «qué sabes de mí», «olvida que…» (verificado con config temporal). Archivo `memoria_larga.json` (ignorado por git); los datos entran al prompt al arrancar BMO (hasta 10). No se probó con voz.
- Sin hacer: revisión de código de la rama (bloque 2), tools propuestos por BMO (5b), filtro de alucinaciones por poca voz, `deep_research` (35 s), probar Nemotron/Pocket TTS/Qwen3.5/LFM3.
