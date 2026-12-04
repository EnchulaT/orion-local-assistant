# Auditoría de calidad del código — 2026-12-03

Alcance: el repo entero (con foco en `agent.py`, que es donde está casi toda la deuda). Solo
informe: **no se cambió código**. Estado de partida: 160 tests pasan; pyflakes limpio salvo lo
listado abajo. Los módulos `audio/`, `core/`, `llm/`, `tools/`, `cara/` están en general bien
(pequeños, con tests, una responsabilidad); el problema es casi todo de `agent.py`.

## Resumen

| # | Hallazgo | Gravedad | Esfuerzo |
|---|---|---|---|
| 1 | `agent.py` tiene 2044 líneas y `BotGUI` hace de todo | alta | grande, por partes |
| 2 | Importar `agent.py` tiene efectos (red, dispositivos, prompts) | alta | medio |
| 3 | La configuración vive en `agent.py` y sus valores por defecto están repetidos | media | medio |
| 4 | Cada salida a pantalla pregunta `if self.cara is not None` | media | chico |
| 5 | `chat_and_respond` (152 líneas) y `_handle_tool_result` (107) son cadenas de if | alta | medio |
| 6 | La confirmación (sí/no) está repartida en tres sitios | media | chico |
| 7 | Lógica duplicada: «think», carga del wake word, «empezar a hablar» | media | chico |
| 8 | Código muerto: 2 módulos, ~20 imports, constantes, envoltorios | baja | chico |
| 9 | Dos caminos de audio (bus y legado) en cada método de audio | media | grande (decisión) |

---

## 1. `agent.py`: 2044 líneas y una clase que lo hace todo

`BotGUI` mezcla siete trabajos distintos: la ventana tkinter, la salida a la cara nueva, el bucle
de turnos, la elección del motor de STT, la cámara, el enrutado del LLM con tools y el protocolo de
resultados de los tools. Lo que más pesa:

| Método | Líneas |
|---|---|
| `__init__` | 154 |
| `chat_and_respond` | 152 |
| `safe_main_execution` | 143 |
| `_handle_tool_result` | 107 |
| `_consumir_stream_llm` | 80 |
| `warm_up_logic` | 65 (40 son comentario) |

El acoplamiento GUI/orquestador era deliberado según el README, pero ya no aplica: con la cara
nueva, **la ventana tkinter está oculta** y solo sigue viva por `master.after`. La GUI dejó de ser
el centro: hoy es una de dos salidas.

**El movimiento grande:** separar en tres piezas y que `agent.py` quede como arranque (< 300 líneas):

- `core/orquestador.py`: el bucle de turnos (`safe_main_execution` + `chat_and_respond` +
  confirmación). No sabe nada de tkinter; habla con una «vista» (punto 4).
- `llm/conversacion.py`: el enrutado (tools nativas, respaldo sin tools, guarda de evidencia,
  resumen de búsquedas) y `_consumir_stream_llm`.
- `gui/ventana_tk.py`: lo que queda de tkinter (animaciones, HUD, texto).

Hacerlo **por pasos** (1 → 8 abajo), cada uno con los tests en verde y una prueba real con
`./start_agent.sh`, no de golpe.

## 2. Importar `agent.py` tiene efectos

Al importar el módulo (no al arrancar) se hace todo esto: `ollama.show(...)`, `ollama.list()`,
consultar el micrófono, cargar los tools del usuario, construir el system prompt y fijar variables
de PulseAudio. Por eso no hay tests de `agent.py`, y por eso `benchmarks/benchmark_tools.py` y
`benchmark_llm_ttft.py` pagan todo ese arranque solo para leer `OLLAMA_OPTIONS_ROUTE`.

Además, los imports están repartidos entre las líneas 14 y 565 mezclados con código, y se
reasignan nombres importados (`BASE_SYSTEM_PROMPT` y `TOOL_FEW_SHOT` se pisan con su variante
compacta; pyflakes lo marca).

**Remedio:** una función `preparar(config)` que haga esas comprobaciones y devuelva un objeto con
`tools`, `system_prompt` y `few_shot`; llamarla desde `__main__`. Las opciones de Ollama pasan a
`llm/opciones.py` (así los benchmarks importan eso y no el agente).

## 3. Configuración: 189 líneas dentro de `agent.py` y valores por defecto repetidos

`DEFAULT_CONFIG` es la lista completa de claves y se mezcla con `config.json`, así que
`CURRENT_CONFIG` siempre tiene todas las claves. Aun así hay **46 llamadas
`CURRENT_CONFIG.get("x", valor)`** con su propio valor de respaldo, que puede contradecir al de
`DEFAULT_CONFIG` sin que nadie lo note. Ejemplo real: `follow_up_seconds` cae a `0` en la línea 1102
y a `6` en la 1148, dentro del mismo turno.

**Remedio:** mover `DEFAULT_CONFIG` + `load_config` a `core/config.py` y leer con `config["x"]`
(sin respaldo: la clave siempre existe). Un test que compruebe que toda clave usada está en
`DEFAULT_CONFIG`.

## 4. Salida a pantalla con `if self.cara is not None` en cada método

`set_state`, `append_to_text`, `_stream_to_text` y `execute_action_and_get_result` empiezan con
`if self.cara is not None: …` y luego actualizan tkinter igual, aunque esté oculta. Es el patrón
«un if más en cada sitio» que crece con cada salida nueva.

**Remedio:** una interfaz chica `Vista` con `estado(s)`, `texto(t)`, `buscar(q)`, `fin_busqueda()`,
`timer(s)`; dos implementaciones (`VistaTk`, y `CaraBMO`, que ya casi la cumple). El agente guarda
una sola vista (o una lista) y llama sin preguntar. Los ifs desaparecen.

`execute_action_and_get_result` además decide que `search_web`/`deep_research` muestran «buscando»
y que `set_timer` dibuja el timer: eso es saber de tools concretos dentro del agente. Mejor que cada
tool declare en el registro lo que muestra (p. ej. `@tool(..., vista="busqueda")`).

## 5. `chat_and_respond` y `_handle_tool_result`: cadenas de if

`chat_and_respond` hace en un solo método: confirmación pendiente, «borra la memoria», atajos,
visión, tools nativas con respaldo sin tools, guarda de evidencia, parseo de argumentos y paso al
tool. Cada caso termina con la misma coreografía (`_say` → `wait_for_tts` → `set_state(IDLE,
"Listo")`), repetida 6 veces.

**Remedio (el movimiento judo):** una lista de manejadores probados en orden, cada uno devuelve si
se encargó del turno:

```python
MANEJADORES = (confirmacion_pendiente, borrar_memoria, atajo_de_tool, vision, conversacion_llm)
```

y el cierre del turno (`wait_for_tts` + IDLE) una sola vez, en el que llama. El parseo de
`tool_calls[0]` (string JSON o dict) va a `tools/` (`tools.leer_llamada(call)`), que es quien
conoce el formato.

`_handle_tool_result` es un `if/elif` de 11 ramas sobre prefijos de texto. Seis de ellas son
«decir un texto fijo» o «decir lo que viene después de `::`». **Remedio:** una tabla
`{código: frase}` y `{prefijo: decir_resto}`; quedan como código solo las 3 ramas con
comportamiento propio (cámara, confirmación, resumen). Los dos prompts de resumen (deep research /
búsqueda normal, ~30 líneas de texto) van a `llm/prompts.py` junto a los demás.

Los prefijos legados (`TIME_RESULT::`, `CALC_RESULT::`, `BATTERY_RESULT::`, `TIMER_RESULT::`,
`CALC_ERROR::`, `TIMER_ERROR::`) **siguen vivos** en `tools/` (13 usos). Pasar esos tools a `SAY::`
(o a retornar texto con `@tool`) permite borrar esas ramas. Cuidado con `TIMER_RESULT::`: la cara lo
usa para saber que hay que dibujar el timer (ver punto 4).

## 6. La confirmación sí/no está en tres sitios

`pending_confirmation`, `pending_confirmation_expiry` y `CONFIRMATION_WINDOW_SECONDS` se leen y
escriben en `safe_main_execution` (vencimiento y disparador), `chat_and_respond` (respuesta) y
`_handle_tool_result` (pregunta). La frase «Se venció el tiempo para confirmar…» está dos veces.

**Remedio:** una clase pura `Confirmacion` en `core/turnos.py` (donde ya están las reglas de
turnos, con tests): `pedir(accion, ahora)`, `pendiente(ahora)`, `vencida(ahora)`, `resolver(texto)`
→ `"si" | "no" | "vencida"`. `_is_affirmative` se funde con `respuesta_confirmacion`, que ya existe
ahí y hace lo mismo mejor.

## 7. Lógica duplicada

- **«think» de los modelos razonadores, dos veces:** `agent.ollama_chat_smart` (con
  `_EXTENDED_THINKING_HINTS`, 6 familias) y `llm/client.ollama_chat_safe` (con
  `THINKING_MODEL_HINTS`, 2 familias). Dos listas que ya no coinciden. Dejar una sola función en
  `llm/client.py` con una sola lista.
- **Carga del wake word, dos veces:** `__init__` (líneas 707-739) y `_nuevo_modelo_wake`, cada una
  con su `try Model(wakeword_model_paths=…) except TypeError: Model(wakeword_models=…)`. Una función
  `audio.wakeword_head.cargar_detector(config)` que use ambas.
- **«Empezar a hablar» en el stream, dos veces:** en `_consumir_stream_llm` el bloque
  `set_state(SPEAKING)` + `"BOT: "` + `started_speaking = True` + `puente.hablo()` está copiado
  (líneas 1635-1640 y 1667-1672). Una función interna.
- **Filtro de basura:** `_is_junk_transcription` vive en `agent.py` (y una copia en
  `audio/stt_whisper.py`) aunque ya existe `core/alucinaciones.py`. Moverlo allí (con sus tests).
  *(Corrección: en una primera versión decía que `normalized` no se usaba; sí se usaba, para dejar
  pasar «sí», «no» y «ok».)*

## 8. Código muerto

- **Módulos sin ningún import:** `audio/wakeword.py` (145 líneas) y `audio/recorder.py` (130). Los
  reemplazaron las variantes `fast_*`.
- `audio/tts_piper.py`: de él solo se usan `wait_for_tts`, `get_random_sound` y el bucle de sonidos
  de «pensando» (su `speak` ya no se usa). Mover esas tres funciones a `audio/fast_tts.py` (o a un
  `audio/sonidos.py`) y borrarlo; hoy `agent.py` mezcla `tts_piper` y `fast_tts` para lo mismo.
- **Imports sin usar en `agent.py`** (pyflakes): `webbrowser`, `wave`, `urllib.parse`, `sys`,
  `subprocess`, `struct`, `select`, `scipy.signal`, `openwakeword`, `numpy`, `io`, `datetime`,
  `contextlib`, `ddgs.DDGS`, `choose_input_samplerate` y Flask (`request`, `jsonify`, `Response`:
  el servidor de teléfono no existe). Los bloques `try: import flask / trafilatura` con sus
  comentarios largos sobran.
- **Constantes y atributos que no se leen:** `WHISPER_SERVER_*` (5 constantes y ~30 líneas de
  comentario; las de verdad están en `audio/stt_whisper.py`), `WHISPER_NUM_THREAD`, el alias
  `OLLAMA_OPTIONS`, `self.whisper_server_proc` / `self.whisper_server_ready` (se escriben, nadie los
  lee), `_split_complete_sentences`.
- **Envoltorios de paso:** `_run_tool_and_respond` (solo llama a `_handle_tool_result`),
  `_start_whisper_server` / `_stop_whisper_server` (solo copian los atributos muertos de arriba).
- Otros: 5 `except: pass` mudos (`agent.py` y `audio/`); `tools/__init__.py` importa
  `nombre_canonico` y `system_enhancements` sin usarlos (el segundo es a propósito, para que se
  registre: marcarlo con `# noqa` y un comentario); cabecera de `agent.py` y título de ventana
  todavía dicen «Raspberry Pi» / «Pi Assistant».

## 9. Dos caminos de audio en cada método (decisión tuya)

Cada método de audio pregunta `if self.audio_bus is not None` y tiene un camino legado que abre su
propio stream: `detect_wake_word_or_ptt`, `record_voice_adaptive`, `record_voice_ptt`, y en
`audio/fast_wakeword.py` `_listen_loop` + `detect_wake_word_or_ptt`, en `fast_recorder.py`
`record_voice_adaptive` + `record_voice_ptt`. El bus está activo por defecto y el barge-in solo
funciona con él.

**Movimiento judo:** quitar el camino legado y que, si el bus no abre, el agente diga por qué y no
arranque (o reintente). Se borran ~300 líneas y todas esas ramas. **Pero** es tu decisión: el camino
legado es el respaldo si el micrófono no abre a 16 kHz por el bus. Si en los logs nunca aparece
«Bus no disponible», es candidato claro.

---

## Orden propuesto (pasos chicos, cada uno con tests en verde y prueba real)

1. Borrar código muerto (punto 8). Sin cambio de comportamiento; lo más barato.
2. Unificar «think» en `llm/client.py` y la carga del wake word (punto 7).
3. `core/config.py` y quitar los valores de respaldo repetidos (punto 3).
4. `Confirmacion` en `core/turnos.py` con tests (punto 6).
5. Tabla de resultados en `_handle_tool_result` + prompts de resumen a `llm/prompts.py` (punto 5).
6. Interfaz `Vista` (punto 4).
7. Manejadores de turno y `llm/conversacion.py` (puntos 1 y 5).
8. `preparar(config)` sin efectos al importar + tests de `agent.py` (punto 2).
9. Opcional, si decides: quitar el camino de audio legado (punto 9).

Con 1-7, `agent.py` debería quedar por debajo de 1000 líneas.


## Hecho (2026-12-03, noche)

Los 9 pasos, cada uno con pyflakes, los tests y `import agent` en verde y un respaldo en
`~/bmo-respaldos/`. Al final, prueba real con `start_agent.sh`: arranca, un turno por PTT
completo (grabar → Nemotron → whisper de respaldo → LLM → barge-in) y cierre limpio.

| Paso | Resultado |
|---|---|
| 1. Código muerto | Fuera `audio/tts_piper.py`, `audio/wakeword.py`, `audio/recorder.py` y ~15 funciones/constantes sin uso de `agent.py`. |
| 2. Duplicados | Una sola lista de modelos con «thinking» (`llm/client.py`), `cargar_detector` para el wake word, `es_basura` en `core/alucinaciones.py`. |
| 3. Configuración | `core/config.py`; el agente lee `CURRENT_CONFIG["clave"]` y un test comprueba que toda clave exista. |
| 4. Confirmación | Clase `Confirmacion` pura en `core/turnos.py`. **Cambio de conducta:** una respuesta ambigua ahora cancela (antes podía contar como «sí» si empezaba con una palabra afirmativa). |
| 5. Resultados de tools | `tools/resultados.interpretar` (tabla) + prompts de resumen en `llm/prompts.py`. |
| 6. Vista | `gui/ventana_tk.VistaTk` y `cara.cliente.CaraBMO` con los mismos métodos; ya no hay `if self.cara` en el agente. |
| 7. Extraer de `agent.py` | Turno como cadena de manejadores; `core/camara.py`, `audio/transcripcion.py`, `llm/stream_hablado.py`. |
| 8. Importar sin efectos | `preparar()` en `__main__`; `llm/opciones.py`, `llm/contexto.py` (los benchmarks ya no importan `agent.py`). |
| 9. Un solo camino de audio | Fuera la grabación/wake word sin bus y la clave `audio_bus`; si el micrófono no abre (3 intentos), el agente se detiene con el motivo. |

Después, con la misma skill:

- **Ctrl+C no cerraba a BMO con la cara activa** (el bucle de tk no deja entrar señales si no hay
  eventos): `BotGUI._latido` cada 250 ms, y `mainloop` sin traza al interrumpir.
- **`FastWhisperSTT` era una copia de `WhisperSTT`** (92 % igual en `start_server`): una sola clase
  en `audio/stt_whisper.py`, con los parámetros rápidos; usa `core.timing.step_timer` en vez de su
  copia. Fuera `audio/fast_stt.py`. Probado: whisper-server y whisper-cli transcriben igual.
- **`system_enhancements.py` re-registraba tres tools de `system_tools.py`** (y avisaba al
  arrancar): las versiones mejoradas pasan a `system_tools.py`; tests en `tests/test_system_tools.py`.

`agent.py`: de 2044 a ~960 líneas.

### Pendiente (no urgente)

- `safe_main_execution` (120 líneas) sigue mezclando disparador, grabación y transcripción.
- Prefijos legados (`TIME_RESULT::`, `CALC_RESULT::`, `BATTERY_RESULT::`) que hoy solo se dicen:
  podrían ser `SAY::` (dejando `TIMER_RESULT::` por la cara).
- `tools/web_search.handle_deep_research` (91 líneas).
