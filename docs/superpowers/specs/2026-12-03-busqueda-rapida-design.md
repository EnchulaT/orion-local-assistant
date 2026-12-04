# Preguntas con búsqueda más rápidas (diseño corto, 2026-12-03)

## Por qué

Lo que más nota el usuario es lo que tarda BMO en las preguntas «fuera de lo establecido». En los logs
casi todas terminan en `search_web`, y ese camino da la primera voz a los **9,5–14 s** de dejar de
hablar, frente a ~1 s de los atajos y ~2,5 s de la charla sin buscar. Le importa también la calidad de
esas respuestas, y que granite4.1:3b siga eligiendo bien los tools.

Desglose medido (logs `[LAT]` + `benchmarks` ad hoc del 2026-12-03, granite4.1:3b en Vulkan):

| Paso | Tiempo |
|---|---|
| El LLM escribe la llamada a `search_web` (~10 tok/s) | ~3,5 s |
| DuckDuckGo: noticias y luego texto, en serie | 1–4 s |
| Leer las notas en el resumen (481 tokens, nunca en caché) | ~2,4 s |
| Primera frase del resumen | ~1,5 s |

Mientras tanto BMO no dice nada (la cara anima la búsqueda; `thinking_sounds` está apagado).

## Objetivos

- Atajo de búsqueda: aviso hablado a ~0,8 s y respuesta a ~4,5–5 s.
- Búsqueda decidida por el LLM: aviso a ~4 s y respuesta a ~8 s.
- Igual calidad de respuesta: se mantienen las 4 fuentes.

## No objetivos y anti-objetivos

- **No cambiar el LLM.** Decisión del usuario: granite es el único que no ha fallado un tool call.
- No tocar el camino de charla sin búsqueda ni `deep_research`.
- **Anti-objetivo:** que la regla dispare búsquedas en comandos («abre spotify», «pon X en youtube»,
  cosas de la tele) o en preguntas que el LLM responde bien solo («qué es una onomatopeya»).
- **Anti-objetivo:** una frase de espera en cada turno. Se apagó el 2026-12-02 (`bridge_after_ms: 0`)
  porque molestaba.

## Enfoques considerados

- **A. Atajo de búsqueda por regla.** Evita que el LLM escriba la llamada (−3,5 s). **Elegido.**
- **B. Búsqueda más corta.** `search_web` ya usa solo fragmentos (4 × 450 caracteres), así que B
  quedó en: noticias y texto en paralelo con tiempo máximo, y notas recortadas a lo pertinente.
  **Elegido.**
- **C. Otro LLM** (Qwen3.5-4B: mejor en tool calling según sus tablas, pero más lento).
  **Descartado por el usuario.**

## Diseño

1. **Atajo de búsqueda** (en `tools/web_search.py`, como frases/patrones de `search_web`, para que
   `match_shortcut` lo elija por especificidad sin tocar `agent.py`). Patrones para preguntas que
   claramente piden información actual o desconocida:
   - noticias y clima;
   - resultados de partidos, «quién ganó», «quién es»;
   - «hoy», «último/a», «busca…» (sin «en youtube», que ya es de `open_youtube`);
   - «cuándo es / cuándo sale».

   La consulta es el texto del usuario, limpio de muletillas («podrías», «por favor», «BMO»).
   «Qué es X» **no** entra: decisión de Claude, las definiciones las responde bien el LLM en ~2,5 s.
   Lo que la regla no reconozca sigue yendo al LLM como hoy.
2. **Búsqueda paralela.** Si la consulta pide noticias, `ddgs.news` y `ddgs.text` se lanzan a la vez,
   y gana noticias si llega con resultados. Tiempo máximo por búsqueda configurable
   (`search_timeout_s`, decisión de Claude: 6 s; con 4 s una búsqueda real se cortó).
3. **Notas recortadas.** Por cada una de las 4 fuentes, se quedan las frases que comparten más
   palabras con la pregunta, hasta ~250 caracteres (antes 450). Las notas bajan de ~480 a ~250 tokens
   (−1,2 s), sin quitar fuentes.
4. **Aviso hablado al buscar**, detrás de `"aviso_busqueda"` (**apagado** hasta instalar la voz de BMO
   entrenada; decisión del usuario).
   - Unas 4 variantes cortas («Déjame buscar eso», «Busco eso», …), elegidas sin repetir la anterior y
     pre-sintetizadas en `audio/frases_cache.py`.
   - Suena en cuanto empieza `search_web`, venga del atajo o del LLM. Nunca en otros turnos.

## Cómo se comprueba

- Pruebas de la regla:
  - deben buscar: «quién ganó el partido de anoche», «noticias de Cali», «cómo está el clima hoy»,
    «busca recetas con maní»;
  - no deben buscar: «abre spotify», «busca X en youtube», «qué es una onomatopeya», «cómo estás»,
    «sube el volumen de la tele», «qué hora es».
- Pruebas del recorte de notas y de la búsqueda paralela, con DDGS falso (sin red).
- `check_tools.py` con las frases de arriba.
- `benchmarks/analizar_logs.py`: `tts_primer_audio` de los turnos con búsqueda, antes y después.

## Queda para quien construye

- La lista exacta de patrones, partiendo de las frases reales de `logs/` (sin commitear su contenido).
- Las variantes del aviso y cómo se integran en la cola del TTS (que no se pisen con la respuesta).
