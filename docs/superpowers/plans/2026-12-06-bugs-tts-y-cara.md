> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# Bugs: TTS entrecortado / finales cortados y cara que se traba (2026-12-06)

Diagnóstico sobre `logs/bmo-20261206-145845.log` (sesión 14:58–16:15) y mediciones con el agente
corriendo.

**Estado (2026-12-06, noche): T1–T4 arreglados**, falta oírlos en el agente. `audio/cola_tts.py`
(`ColaTTS`: hilo sintetizador → hilo reproductor, un solo stream con `latency="high"`, 200 ms de
silencio al final de cada frase, se drena antes de apagar `tts_active`) reemplaza a
`agent._tts_worker` y `fast_tts.speak`; `llm/stream_hablado.py` no dice el pedazo final si
`done_reason == "length"`. Tests: `tests/test_cola_tts.py`, `tests/test_stream_hablado.py`.
Pendientes: C1, C2, C3 (la cara).

## Contexto que agravó todo

De 14:58 a 15:18 estaba corriendo `generar_sinteticas` (Qwen TTS + llama-server, 760 frases en
229 min) en la **misma iGPU Intel (Vulkan0)** que usa Ollama. Se nota en el log:

- Warmup del LLM: 62,6 s. Respuestas del LLM: 34–63 s en total, primer token 6–33 s.
- whisper-server: **24 s** para transcribir ~0,6 s de audio (15:11:33); después del generador, 3,5–3,9 s.

Esto no es el bug, pero lo empeora mucho. Para probar los arreglos: **con el generador apagado**,
y repetir una vez con carga para ver que aguantan.

## TTS

### T1. Hueco entre frases: se sintetiza la siguiente frase solo cuando termina de sonar la actual

`agent._tts_worker` (agent.py:1031) saca una frase y llama a `fast_tts.speak`, que **sintetiza y
luego reproduce** (audio/fast_tts.py:319). La frase N+1 empieza a sintetizarse cuando N terminó de
sonar. Medido: Piper `es_MX-claude-high` tarda **0,43–0,50 s** en una frase de ~10 s de audio con la
máquina tranquila (más con carga). Ese es el silencio entre frases.

Arreglo: separar en dos etapas. Un hilo sintetiza (cola de texto → cola de audio) y otro reproduce
(cola de audio → altavoz), así la frase N+1 ya está lista cuando acaba N. Mantener
`dicho_en_turno`, `interrupted` (vaciar las dos colas), `tts_active` y `wait_for_tts`.

### T2. Un stream de audio nuevo por frase, con `latency="low"`

Cada frase abre y cierra su propio `sd.RawOutputStream(latency="low", blocksize=2048)`
(fast_tts.py:353). En PipeWire eso crea y destruye un nodo por frase (el arranque se puede comer
el principio) y con latencia baja cualquier tirón de CPU o del GIL da *underrun* (cortecito audible).
Mientras BMO habla siguen corriendo en el mismo proceso el wake word (ONNX por frame; se ve en el
log, `[Oww]` imprime durante el habla), el stream del LLM y el de la cara.

Arreglo: un solo stream de salida que viva todo el turno (o todo el agente) alimentado por el hilo
reproductor de T1, con `latency="high"` (o un valor explícito ~0,1–0,2 s). La latencia extra no
importa: lo caro es el LLM, no 100 ms de búfer.

### T3. Se corta la última sílaba de cada frase

El audio de Piper termina pegado a la última sílaba (medido: pico de 350–550 en los últimos 50 ms,
no termina en silencio) y el stream se cierra justo al acabar. Lo que quede en el búfer de
PipeWire/plugin ALSA al cerrar se pierde.

Arreglo: añadir ~250 ms de silencio al final de cada frase antes de `stream.stop()` (o, con el
stream único de T2, solo al final del turno). Probar a oído con una frase que termine en
consonante («…de Stark Industries.»).

### T4. Respuestas largas cortadas por `num_predict`

La respuesta del 3D (15:07–15:09) terminó diciendo solo **«3»**: el LLM llegó al techo de tokens
a mitad de la lista. La respuesta directa del LLM sale de la llamada de routing, que usa
`OLLAMA_OPTIONS_ROUTE` con `num_predict: 220` (llm/opciones.py:17); `llm/stream_hablado.py` no mira
`done_reason`.

Arreglo: en `consumir_stream`, si el último chunk trae `done_reason == "length"`, no decir el
fragmento final incompleto (lo que quede sin puntuación de cierre) y, si se quiere, cerrar con una
frase fija tipo «…y hay más, ¿te sigo contando?». Además, valorar subir `num_predict` del routing
cuando la respuesta es texto (no tool) o insistir en el prompt en respuestas de 2–3 frases.
Test: un stream falso que termina con `done_reason="length"` a mitad de frase.

## Cara

### C1. La cara se redibuja a 60 fps siempre, también escondida y sin cambios

`cara/web/bmo.js:217`: `requestAnimationFrame` pinta el canvas en cada cuadro aunque nada cambie,
y sigue cuando la cara está escondida (`#bmo.oculto` solo la vuelve transparente; la ventana sigue
mapeada). Medido a las 16:15 con la cara **escondida y BMO en reposo**: **WebKitWebProcess 45 % de
CPU**, `ventana.py` 5 %, pipewire 11 %. El canvas es de 91×63, así que el costo es componer y
presentar una ventana transparente a 60 fps, no el dibujo.

Arreglo:
1. Bandera «sucio»: `P.cuadro` solo pinta si hay transición en curso (`p.hacia`), parpadeo, disuelto,
   vista `busca`/`timer` o habla; si no, el bucle no vuelve a pedir cuadro hasta el próximo cambio.
2. Al esconder (`esconder: true`), parar el bucle por completo; al mostrar, reanudarlo.
3. Medir con `top` antes y después (escondida, reposo, hablando).

**Hecho (2026-12-06 22:35).** Solo `cara/web/bmo.js`: bandera `p.sucio`, `const animando` al principio
de `p.cuadro` (antes del bloque `p.hacia`), el bucle no llama a `P.cuadro` si `#bmo` tiene `oculto`, y
`recibir` marca `P.sucio` al volver a mostrarse. Medido con `top -b` (`ventana.py` suelta, reposo):

| Caso | Antes | Después |
|---|---|---|
| Visible, reposo | 10,6–14,7 % | 3,2–4,8 % |
| Escondida, reposo | 45 % (16:15) | 0–1,2 % |

Verificado con `--demo` y capturas (`grim`): parpadea, mira a los lados, temporizador y disuelto siguen
animando. `pytest`: 432 passed. Falta que el usuario confirme de vista (B5: hablar, lupa, timer).

### C2. Compite por la iGPU con Ollama

Ollama corre en la iGPU Intel (Vulkan0), la misma que usan Hyprland y el compositing de WebKit.
Mientras el LLM genera, la cara puede perder cuadros (la animación se traba justo cuando
«piensa»/«habla»). Hipótesis por confirmar: probar la ventana con composición por software
(`WEBKIT_DISABLE_COMPOSITING_MODE=1` en el entorno del subproceso, o
`set_hardware_acceleration_policy(NEVER)` en `cara/ventana.py`); con 91×63 píxeles escalados no
hace falta GPU. Comparar a ojo con el LLM generando y con `top`.

### C3. (menor) La boca no sigue al audio

La boca se mueve con un temporizador (`hablar()` en bmo.js) mientras el estado sea SPEAKING; en los
huecos entre frases (T1) sigue moviéndose sin sonido. Después de T1/T2 los huecos casi desaparecen;
si sigue notándose, mandar a la cara «callado/hablando» desde el hilo reproductor
(`ctx.current_volume` ya existe en fast_tts).

## Orden sugerido

1. C1 (barato, mucho impacto en CPU; también ayuda al TTS).
2. T3 (una línea: silencio al final).
3. T4 (test + manejo de `done_reason`).
4. T1 + T2 juntos (reestructurar `fast_tts.speak` en sintetizador + reproductor con stream único).
5. C2 (experimento), C3 si hace falta.

Validar cada paso corriendo `./start_agent.sh` con respuestas largas («cuéntame la trama de Iron
Man 2») y revisando el log nuevo en `logs/`; tests con `./venv/bin/python -m pytest tests -q`.
