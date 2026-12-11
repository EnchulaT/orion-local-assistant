# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Trabajo pendiente y reglas para retomar: `docs/superpowers/PENDIENTES.md` (léelo primero; los planes de `docs/superpowers/plans/` son solo contexto).**

Proyecto: BMO, asistente de voz local (wake word → whisper.cpp → Ollama con tool calling → Piper TTS) con GUI tkinter animada. Fork personal de brenpoly/be-more-agent, adaptado a Linux x86_64 + Vulkan. Código, comentarios, commits y README están en español: mantener ese idioma.

## Comandos

```bash
./instalar.sh                          # instalación completa en Linux (paquetes, venv, whisper.cpp, modelos, Ollama); idempotente
./start_agent.sh                      # arranque real: activa venv, exporta LD_LIBRARY_PATH de whisper.cpp/build/bin, corre agent.py
# start_agent.sh arranca Ollama con Vulkan si no corre (BMO_OLLAMA_VULKAN=0 = CPU); si ya corre sin Vulkan, avisa

python check_tools.py                 # prueba frases-atajo sin micrófono/GUI/Ollama (dry-run)
python check_tools.py "pon X en youtube" "abre spotify"
python check_tools.py --run "abre univalle"   # ejecuta el handler de verdad

python benchmarks/benchmark_models.py   # latencia/precisión de modelos LLM
python benchmarks/benchmark_tools.py    # fidelidad del LLM eligiendo tools (usa TOOLS/prompts reales de tools/ y llm/)
python benchmarks/benchmark_whisper.py  # STT CPU vs Vulkan
python benchmarks/benchmark_turn.py     # fin de turno sobre el corpus (energía vs VAD + Smart Turn)
python benchmarks/benchmark_stt_corpus.py   # WER whisper vs Parakeet (whisper-server propio en :8179)
python benchmarks/benchmark_llm_ttft.py --etiqueta cpu   # TTFT del LLM con el prompt real

./venv/bin/python -m pytest tests -q   # tests (sin micrófono, GUI ni Ollama)
/usr/bin/python3 cara/ventana.py --demo   # cara de BMO sola, con el guion de demostración (o abrir cara/web/index.html?demo en el navegador)
bash scripts/descargar_modelos.sh      # Silero VAD, Smart Turn y Parakeet a models/ (idempotente)
```

Tests con pytest en `tests/` (los que necesitan un modelo de `models/` se saltan si falta). No hay linter. `check_tools.py` es la verificación rápida para cambios en `tools/`. Los cambios de audio/GUI se validan además corriendo el agente: `start_agent.sh` deja un log por ejecución en `logs/`. El test de latencia de Smart Turn (`tests/test_turn.py`) usa la llamada más rápida de 10 (< 100 ms), así que aguanta una CPU ocupada.

`instalar.sh` es la instalación (Arch probado; Debian/Ubuntu y Fedora con lista de paquetes sin probar) y `scripts/descargar_modelos.sh` baja todos los modelos. `whisper.cpp/`, `piper/`, `venv/`, `models/` no están versionados.

## Arquitectura

- **`agent.py`** (`BotGUI`) es el orquestador: `safe_main_execution` (wake word/PTT → grabar → transcribir) y `chat_and_respond`, que prueba en orden los manejadores de turno (`_turno_confirmacion` → `_turno_borrar_memoria` → `_turno_atajo` → `_turno_llm`; el primero que se encarga gana, y `_cerrar_turno` deja IDLE). Importarlo no tiene efectos: `preparar()` (llamado en `__main__`) hace la cancelación de eco, los avisos que consultan a Ollama, el micrófono y el contexto del LLM. La salida a pantalla va a **una vista** (`self.vista`): `cara.cliente.CaraBMO` o `gui/ventana_tk.VistaTk`, con los mismos métodos (`estado`, `texto_usuario`, `inicio_respuesta`/`respuesta`/`fin_respuesta`, `buscar`, `timer`…). Los módulos de `audio/`, `llm/`, `core/`, `tools/` no importan `agent.py` y reciben la instancia como `ctx`/`context`.
- **Config** (`core/config.py`): `DEFAULT_CONFIG` es la lista completa de claves y se mezcla con `config.json` y luego con `config.local.json` (lo de cada máquina: IP/MAC de la TV, micrófono; no versionado), así que el agente lee `CURRENT_CONFIG["clave"]` sin valor de respaldo (`tests/test_config.py` comprueba que toda clave leída exista). Los módulos de `audio/` usan `.get` con respaldo porque también se usan sueltos.
- **Pipeline de tiempo real** (cada pieza detrás de una clave de `DEFAULT_CONFIG`): `audio/bus.py` (`AudioBus`, un solo micrófono a 16 kHz en frames de 512; es el **único** camino del micrófono: si no abre, el agente se detiene con el motivo) alimenta al wake word (`fast_wakeword.WakeWordFeeder`), a la grabación (`fast_recorder.record_from_bus`) y al vigilante de barge-in (`audio/barge_in.py`). El fin de turno lo decide `audio/endpointing.py`: `EnergyEndpointer` o `VadTurnEndpointer` (Silero `audio/vad.py` + Smart Turn `audio/turn.py`, que usa el log-mel en numpy de `audio/mel.py`). Las reglas puras de turnos están en `core/turnos.py` y el corte del texto para el TTS en `core/text_split.py`. Modelos en `models/` (no versionado).
- **Audio**: `audio/fast_wakeword.py` (wake word por el bus), `fast_recorder.py` (grabación del turno), `fast_tts.py` (Piper persistente, efectos de sonido, `sintetizar_frase`), `cola_tts.py` (`ColaTTS`: un hilo sintetiza la frase siguiente mientras otro reproduce la actual por un solo stream de latencia alta, con 200 ms de silencio al final de cada frase; `tts_active` se apaga después de drenar) y `stt_whisper.py` (`WhisperSTT`, contra un `whisper-server` persistente en `127.0.0.1:8178` con fallback a `whisper-cli`). El wake word se carga con `audio/wakeword_head.cargar_detector` (cabeza personal o el modelo original). Qué motor transcribe cada turno lo decide `audio/transcripcion.Transcriptor`: con `"stt_engine": "nemotron"` (`audio/stt_nemotron.py`, sherpa-onnx) el texto se calcula **mientras se graba** (`record_from_bus` le pasa los frames a un `TranscriptorEnVivo` desde `nemotron_margen_ms` antes de la voz; con más audio previo Nemotron se equivoca el doble); whisper queda para confirmaciones y de respaldo (solo si el audio tuvo nivel, y descartando sus alucinaciones típicas).
- **Cara** (`cara/`, `"interfaz": "cara"`, por defecto): ventanita pixel art abajo a la izquierda. `cara/ventana.py` es un proceso aparte (GTK3 + WebKit2 4.1 con el **Python del sistema**, que trae `gi`; el venv no) que muestra `cara/web/index.html` + `bmo.js` (renderizador de la maqueta aprobada; diseño en `docs/superpowers/specs/2026-12-03-cara-bmo-design.md`). `agent.py` la lanza con `cara/cliente.CaraBMO` (que es una de las dos vistas) y le manda órdenes JSON por stdin; la raíz de tkinter queda oculta (`withdraw`; su bucle sigue, con un `_latido` periódico para que Ctrl+C funcione). Si la cara no arranca, se usa `VistaTk`. Atajos: `cara/control.py` (socket Unix en `$XDG_RUNTIME_DIR/bmo-control.sock`) llamado por los binds de `cara/hyprland.conf` (SUPER+ALT+B hablar, I interrumpir, H esconder), que también trae las reglas de ventana (app-id `bmo-cara`) y se incluye desde `~/.config/hypr/hyprland.conf`.
- **LLM** (`llm/`): `client.ollama_chat_safe` pasa bien `keep_alive` y añade `think=False` a las familias de `THINKING_MODEL_HINTS` (evita latencias enormes; si el modelo no acepta `think`, lo recuerda). `opciones.py` tiene las opciones de Ollama; `prompts.py` el system prompt base, los few-shots y los prompts de resumen de búsquedas; `contexto.preparar_llm(config)` carga los tools del usuario y arma tools + few-shots + system prompt (lo usan el agente y los benchmarks, que así no importan `agent.py`). `stream_hablado.consumir_stream` dice la respuesta por frases mientras llega o junta los tool calls.

### Sistema de tools (`tools/`)

Flujo de una petición: `_turno_atajo` primero intenta `tools.match_shortcut(texto)` (regex determinístico, porque los modelos de 1-3B eligen mal los tools); si no hay match, se pasa al LLM con `TOOLS` como tools nativos de Ollama. Ambos caminos terminan en `execute_tool` → `_handle_tool_result`. La llamada del LLM se lee con `tools.leer_llamada` y pasa antes por la guarda de evidencia (`tools.tiene_evidencia`).

- `registry.py`: registro central (schemas, handlers, alias, atajos). Las frases se comparan en minúsculas y sin tildes (`_fold` preserva 1:1 las posiciones para extraer argumentos del texto original). Si varios atajos coinciden gana el **más específico** (más texto literal, menos `{huecos}`), no el primero cargado. Re-registrar un nombre reemplaza el anterior.
- `decorator.py` (`@tool`): construye el schema desde la firma de la función; los `{huecos}` de `frases` llegan como kwargs; un parámetro `context` recibe la GUI; convierte tipos anotados (`int`/`float`/`bool`). El valor de retorno se envuelve en `SAY::` (se dice tal cual, sin pasar por el LLM) salvo que ya tenga forma `MAYUS::` o sea un código especial.
- `loader.py`: auto-carga `tools/mis_tools/*.py` (ignora `_*.py`; un archivo roto se reporta y no tumba al agente) y `tools.yaml` (acciones `abrir_url` / `comando`, este último sin shell).
- **Recordatorios** (`tools/recordatorios.py` + `core/recordatorios.py`, que entiende fechas en español: «mañana a las 3», «en 20 minutos», «el lunes», «la próxima vez que abra X», «cuando vuelva»): se guardan en `recordatorios.json` (no versionado) y el `Vigilante` (hilo, cada 10 s) los dice por `avisos.avisar` solo si `core/presencia.Presencia` dice que estás (mouse/ventana activa de `hyprctl` en los últimos `presencia_ausente_min`; pantalla completa cuenta); si no, esperan a que vuelvas («Hace 2 horas te tocaba…»). La primera presencia de cada día dice el resumen (`resumen_del_dia`). «recuerda que …» sin fecha sigue siendo memoria larga.
- **Varias órdenes** (`registry.match_varios`): «prende la tele y abre youtube» se parte por «y / luego / después / ,» y se ejecuta en orden solo si CADA pedazo es un atajo (si no, la frase entera va a `match_shortcut`: «busca perros y gatos» es una búsqueda). Tras un pedazo de la tele, los siguientes prueban primero con «en la tele». `@tool(patrones=[...])` acepta regex crudos (anclados `^…$` para órdenes de frase completa, como «BMO, desaparece» en `tools/ventana_bmo.py`).
- **Atajo de búsqueda** (`tools/web_search.SEARCH_SHORTCUT_PATTERNS`, clave `busqueda_atajo`): «noticias…», «quién ganó/quién es…», «busca…» van directo a `search_web` con el texto limpio (`limpiar_consulta`), sin esperar a que el LLM escriba la llamada (~3,5 s). «Qué es X» no entra (lo responde el LLM). Los patrones largos de `deep_research`/`open_youtube` ganan por especificidad: lo que siga a «quién es» va en un lookahead para no sumar texto literal. Las fuentes (`tools/fuentes.py`, gratis y sin clave) se piden en paralelo con `search_timeout_s`: DuckDuckGo siempre, Google News RSS (con fecha) si la consulta suena a noticia, Wikipedia si es «quién es / qué es»; las notas llevan la fecha de hoy. El clima es un tool aparte (`clima`, Open-Meteo, `ciudad` en `config.local.json`) que responde directo con `SAY::`; `aviso_busqueda` (apagado) dice «Déjame buscar eso» al empezar. Diseño: `docs/superpowers/specs/2026-12-03-busqueda-rapida-design.md`.
- **Abrir cualquier app** (`tools/apps.py`, tool `abrir_app`): «abre discord / la calculadora / el navegador» busca en los `.desktop` (sistema, usuario, Flatpak) por nombre, nombre genérico y palabras clave, y abre con `gtk-launch`. Patrón anclado a frase completa; los atajos con frases propias («abre youtube», «abre spotify», «… en la tele») ganan por especificidad.
- `tools/__init__.py` importa los módulos built-in (`system_tools`, `web_search`, `vision`, `telephony`) para que se registren.
- **Protocolo de resultados** (interpretado en `tools/resultados.interpretar`, que da `(tipo, valor)`; `BotGUI._handle_tool_result` solo actúa según el tipo): `SAY::texto`, `SILENCIO` (el tool actúa y BMO no dice nada), `CONFIRM_ACTION::<acción>` (apagar/reiniciar/suspender piden "sí" verbal dentro de una ventana de tiempo), `IMAGE_CAPTURE_TRIGGERED` (captura cámara y re-llama con el modelo de visión), `SCREEN_CAPTURE_TRIGGERED` (tool `ver_pantalla`: `core/pantalla.capturar` con `grim` del monitor activo, reducida a 896 px en `$XDG_RUNTIME_DIR`, y `_responder_con_vision(es_pantalla=True)`; el modelo de visión por defecto es `gemma4:e2b`), `INVALID_ACTION`, `SEARCH_EMPTY`, `SEARCH_ERROR`, más prefijos legados `TIME_RESULT::`, `CALC_RESULT::`, etc. Tools nuevos deben usar `SAY::` (o simplemente retornar texto vía `@tool`), sin tocar `agent.py`.
- `"generic_tools_enabled": false` en `config.json` desactiva `mis_tools/` + `tools.yaml` + los atajos genéricos y vuelve a los atajos fijos legados de `deep_research`/`open_youtube`. Mantener ese camino funcionando.

## Notas

- Rutas relativas (`config.json`, `./wakeword.onnx`, `./whisper.cpp/...`, `sounds/`, `faces/`): el agente asume que el CWD es la raíz del repo (lo garantiza `start_agent.sh`).
- `config.json` sí está versionado y es **público** (el repo está en GitHub): nada personal ahí, va en `config.local.json`. `memory.json`, `tv_token.txt` (credencial de la TV Samsung), `config.local.json`, `config.json.save*` y el corpus grabado (`benchmarks/corpus/*.wav`, la voz del usuario) están en `.gitignore`.
- **No escuchar sin wake word en esta casa:** Silero detecta «voz» (TV, gente) 4–10 veces por minuto en el ambiente. Por eso `follow_up_seconds` está en 0. Tampoco poner pre-roll tras el wake word: el audio previo es «bmo» y el endpointer cierra el turno con él.
- **Barge-in apagado por defecto:** con parlantes y sin `aec_enabled`, el vigilante oye a BMO (voz y sonidos de «pensando») y lo interrumpe solo. El vigilante guarda sus activaciones en `<wake_word_save_activations>/barge`.
- **No poner marcas en la memoria del LLM** (como «[interrumpido]»): el modelo de 3B las copia como respuesta.
- `models/` y `logs/` no están versionados (los logs contienen lo que dice el usuario).
- `check_whatsapp`/`send_whatsapp` son stubs y el servidor de teléfono (`phone_server_*`, `_start_phone_server`) no está implementado.
- `tools/mis_tools/control_tv.py` controla una TV Samsung por red local (WebSocket `samsungtvws`, Wake-on-LAN, DIAL en :8080); IP/MAC en `config.local.json` (`tv_ip`, `tv_mac`).
- `aec_enabled` solo actúa si existe la fuente `bmo_ec_source` de PipeWire (`config/pipewire/`); si no, avisa y sigue sin AEC.
