# Plan de la noche (2026-12-03): BMO al siguiente nivel, sin supervisión

Lo ejecuta Claude de principio a fin mientras el usuario duerme. **No hay a quién preguntarle:** ante
una duda, elegir la opción reversible, dejarla detrás de una clave de configuración apagada y
anotarla en el reporte de la mañana.

Antes de empezar, leer: `CLAUDE.md`, `docs/superpowers/ESTADO-2026-12-02.md` (entero) y la memoria.

## Reglas (no negociables)

1. **Rama nueva** `feature/bmo-noche-2026-12-03`, creada desde `feature/bmo-tiempo-real`. Commits
   pequeños, en español, uno por cambio. **Nada de `git push`** ni de tocar `main`.
2. `./venv/bin/python -m pytest tests -q` y `./venv/bin/python check_tools.py` deben pasar **antes de
   cada commit**. Todo arreglo de un bug va con su test.
3. **No usar el micrófono ni los parlantes, y no arrancar BMO** (`agent.py`, `start_agent.sh`): es de
   noche y nadie puede validar el audio. Lo que necesite oído o voz se deja anotado para la mañana.
4. **No tocar el sistema**: nada de `sudo`, PipeWire, servicios de systemd ni archivos fuera del repo.
   No reiniciar el `ollama serve` del usuario (para Vulkan, usar una instancia aparte; ver bloque 1).
5. **No tocar datos del usuario**: `benchmarks/wakeword/`, `voz_bmo/datos/`, `logs/`, `memory.json`,
   `tv_token.txt`. Los logs se leen, no se modifican.
6. **Comportamiento nuevo, apagado por defecto**: toda función nueva va detrás de una clave de
   `DEFAULT_CONFIG` en `false`/`0`, con comentario. El usuario decide en la mañana qué encender.
   Excepción: arreglos de bugs claros (con test).
7. **Nada de PyTorch ni transformers en el agente** (sí en herramientas aparte, en su propio venv).
   No instalar paquetes en `venv/` salvo que un bloque lo pida explícitamente.
8. **Medir antes de afirmar**: cada mejora de rapidez o calidad, con números en el reporte. Si una
   medición no se puede hacer, decirlo.
9. **Si un bloque se traba** (permiso denegado, error que no se resuelve en ~30 min), anotarlo en el
   reporte y pasar al siguiente. No forzar los permisos.

## Bloque 0: preparación (15 min)

- Crear la rama; correr tests y `check_tools.py` (deben pasar: punto de partida).
- Comprobar `ollama list` y que `granite4.1:3b` responda. Si Ollama no corre, saltar los bloques que
  lo necesitan (1b, 1c, 4) y anotarlo.

## Bloque R: investigación de tecnologías más nuevas (1–2 h, antes de todo lo demás)

Pedido del usuario: buscar qué partes del proyecto podrían actualizarse a tecnologías más nuevas, que
no existían o no se tuvieron en cuenta cuando se armó. **No juzgar ni descartar nada**: el objetivo es
un catálogo amplio. El usuario decide después qué le interesa.

- **Primero, mirar si el usuario dejó el resultado de Claude Research** en
  `docs/investigacion/claude-research-2026-12-03.md` (el pedido está en
  `docs/investigacion/PROMPT-claude-research.md`). Si está: leerlo, y solo completar lo que falte
  (piezas o ideas sin cubrir) en el documento de salida, citándolo. Si no está: hacer la
  investigación completa como se describe abajo.
- Hacer primero un inventario de las piezas (wake word, VAD y fin de turno, STT, LLM y su servidor,
  tool calling, TTS, voz, GUI, cancelación de eco, memoria, cámara/visión, búsqueda web, control de la
  TV, arranque y empaquetado) con lo que usa hoy cada una (leer el código y `CLAUDE.md`).
- Buscar alternativas por pieza (skill `anthropic-skills:deep-research`, o búsquedas web si no hay
  subagentes). Incluir también ideas nuevas que no reemplazan nada (ej. modelos de voz a voz,
  verificación de hablante, agentes que crean tools).
- Por cada hallazgo: qué es, qué parte del proyecto toca, enlace, fecha o versión, si corre local en
  CPU/iGPU Intel, y qué podría mejorar. **Sin recomendaciones ni filtros**: si hay dudas, se incluye.
- Salida: `docs/investigacion/tecnologias-2026-12-03.md`. **No instalar ni cambiar nada** a partir de
  la investigación esta noche: solo el documento.

## Bloque 1: las mediciones pendientes (1–2 h)

a. **STT, whisper frente a Parakeet**:
   `./venv/bin/python benchmarks/benchmark_stt_corpus.py > benchmarks/results/stt_corpus.md`.
   **No cambiar `stt_engine`**: decide el usuario. Resumir en el reporte: WER y latencia por tipo de
   frase, y la recomendación.
b. **LLM en CPU**: `./venv/bin/python benchmarks/benchmark_llm_ttft.py --etiqueta cpu > benchmarks/results/llm_cpu.md`.
c. **LLM con Vulkan, en una instancia aparte** (no toca la del usuario):
   `OLLAMA_HOST=127.0.0.1:11435 OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1 ollama serve` en segundo plano, y
   el benchmark con `OLLAMA_HOST=127.0.0.1:11435`. Comprobar con `OLLAMA_HOST=... ollama ps` que diga
   GPU. Al terminar, cerrar esa instancia. Si gana en TTFT y tok/s, documentar en el README cómo
   arrancar Ollama así (no cambiarlo).

## Bloque 2: revisión de código de la rama (2–3 h)

- Revisar todo `git diff main...feature/bmo-tiempo-real` buscando bugs reales (skill
  `superpowers:requesting-code-review` o una revisión propia a fondo). Prioridad: hilos (bus,
  vigilante, TTS, `set_state` desde hilos), salidas con Escape, caminos de fallback (sin bus, sin
  modelos, sin piper-tts), memoria del LLM y confirmaciones de apagar/reiniciar.
- Arreglar solo lo **confirmado** (reproducido o demostrado leyendo el código), cada uno con su test.
  Lo dudoso va al reporte.
- Conocido: `tests/test_turn.py` (latencia < 100 ms) falla con la CPU ocupada. Hacerlo robusto sin
  perder su propósito (detectar un modelo equivocado).

## Bloque 3: fiabilidad a partir de los logs reales (1–2 h)

Datos: `logs/*.log` (tres sesiones del 2026-12-02). Problemas ya vistos:
- Whisper alucina con clips casi vacíos («¿Cuáles son las que se han hecho?», «All right.»,
  «¿Qué? ¿Qué? ¿Qué?») y BMO actúa sobre eso (hasta buscó «cuáles son» en internet).
- `deep_research`: 35 s hasta el primer audio.
- `vision_model` «moondream» no instalado: la cámara falla con un error poco claro.

Tareas:
- `benchmarks/analizar_logs.py`: resume cada log (turnos, transcripciones, rutas, tools, errores,
  latencias `[LAT]`, interrupciones) y marca transcripciones sospechosas. Sirve también para el
  bloque 5.
- Filtro de alucinaciones basado en datos: además de la lista actual, descartar la transcripción si el
  audio tuvo muy poca voz (Silero) para la cantidad de texto, o si es una frase típica de alucinación.
  Medir contra el corpus (`benchmarks/corpus/`, 50 frases reales): **0 frases reales rechazadas**.
- Mensaje claro si falta el modelo de visión (y comprobarlo al arrancar, como los demás modelos).
- `deep_research`: medir dónde se van los 35 s y proponer (o hacer, si es claro y medible) la mejora.

## Bloque 4: el prompt, la palanca grande de velocidad del LLM (2–3 h)

Medido el 2026-12-02: con 3264 tokens de system prompt + few-shots + tools, granite genera ~8 tok/s
frente a ~14,5 con un prompt corto.
- Medir cuántos tokens aporta cada parte (system prompt, few-shots, schemas de tools).
- Diseñar una versión compacta (menos few-shots, descripciones de tools más cortas, sin texto
  redundante). Comparar con `benchmarks/benchmark_tools.py` (fidelidad eligiendo tools, con
  `--repeats` para que no sea ruido) y `benchmark_llm_ttft.py` (velocidad).
- Si la versión compacta **no baja la fidelidad** y es más rápida, dejarla detrás de
  `"prompt_compacto": false` con los números en el reporte. Si baja la fidelidad, reportar y no
  dejarla.

## Bloque 5: hacia un «Jarvis» (resto de la noche)

Todo apagado por defecto (regla 6) y con tests.

a. **Memoria de largo plazo**: tools `recordar` («recuerda que mi hermana se llama Ana»),
   `que_sabes_de_mi` y `olvidar`, en un archivo propio ignorado por git. Los datos recordados se dan
   al LLM de forma compacta (sin inflar el prompt: ver bloque 4). Clave: `"memoria_larga": false`.
b. **BMO propone sus propios tools, con aprobación humana**:
   - Cuando BMO no sabe hacer algo que le piden, registra la petición.
   - `scripts/proponer_tools.py` (correr a mano, o en la mañana) usa el LLM para proponer tools
     **solo declarativos**, en el formato de `tools.yaml` (`abrir_url`, o `comando` de una lista
     permitida). Nunca Python generado.
   - Las propuestas van a `tools/propuestos/` y **no se cargan**. `scripts/aprobar_tool.py` las
     muestra, valida y, solo si el usuario dice que sí, las pasa a `tools.yaml`.
   - Prohibido: ejecutar código generado por el LLM, o que una propuesta se active sin que el usuario
     la apruebe a mano.
c. **Automejora como reporte**: `analizar_logs.py` (bloque 3) produce una lista de fallos con
   propuestas concretas (frases que el STT confunde, tools mal elegidos, atajos que faltan). El usuario
   decide cuáles aplicar.

## Bloque final: el reporte de la mañana

`docs/superpowers/REPORTE-NOCHE-2026-12-03.md`, escrito para alguien que no es experto:
- Qué cambió (cada commit, en una línea) y qué se midió (tablas).
- **Qué tiene que decidir o probar el usuario**, en una lista corta y en orden, con el comando exacto.
- Qué no se pudo hacer y por qué.
- Actualizar `ESTADO-2026-12-02.md` con un resumen y el enlace al reporte.

## Para mañana, con el usuario despierto (NO tocar esta noche)

**Rediseño visual de BMO** (conversación de diseño iniciada el 2026-12-03, sin terminar):
- Problema: la ventana de 800×480 ocupa mucho espacio y está siempre abierta; las caras ayudan a saber
  qué pasa, pero sin animación se ven feas (hoy son 1–4 imágenes fijas por estado).
- Lo que quiere: que BMO aparezca **solo cuando lo llama**, desde que dice «bmo» hasta que termina de
  responder, en una ventanita abajo a la izquierda, con una animación de entrada y caras animadas de
  verdad (motion graphics).
- Ya identificado: en Hyprland/Wayland la ubicación y el «siempre encima» se logran con reglas de
  Hyprland (fuera del repo); tkinter se queda corto para animación suave; la GUI está mezclada con la
  lógica en `agent.py`.
- Siguiente paso: seguir la conversación de diseño (skill `superpowers:brainstorming`) con el usuario.
  La investigación del bloque R puede aportar opciones de tecnología para la GUI.
