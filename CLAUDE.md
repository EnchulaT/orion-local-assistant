# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Proyecto: BMO, asistente de voz local (wake word → whisper.cpp → Ollama con tool calling → Piper TTS) con GUI tkinter animada. Fork personal de brenpoly/be-more-agent, adaptado a Linux x86_64 + Vulkan. Código, comentarios, commits y README están en español: mantener ese idioma.

## Comandos

```bash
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
bash scripts/descargar_modelos.sh      # Silero VAD, Smart Turn y Parakeet a models/ (idempotente)
```

Tests con pytest en `tests/` (los que necesitan un modelo de `models/` se saltan si falta). No hay linter. `check_tools.py` es la verificación rápida para cambios en `tools/`. Los cambios de audio/GUI se validan además corriendo el agente: `start_agent.sh` deja un log por ejecución en `logs/`. El test de latencia de Smart Turn (`tests/test_turn.py`) usa la llamada más rápida de 10 (< 100 ms), así que aguanta una CPU ocupada.

`setup.sh` es legado de Raspberry Pi y no refleja la instalación actual. `whisper.cpp/`, `piper/`, `venv/` no están versionados.

## Arquitectura

- **`agent.py`** concentra la GUI (`BotGUI`, tkinter) y la orquestación del pipeline (`safe_main_execution` → wake word/PTT → grabar → transcribir → `chat_and_respond`). Lee `config.json` al importarse (`CURRENT_CONFIG`, mezclado con `DEFAULT_CONFIG`, que es la lista completa de claves). El acoplamiento GUI/orquestador es deliberado (ver README); los módulos de `audio/`, `llm/`, `core/`, `tools/` no importan `agent.py` y reciben la instancia de la GUI como `ctx`/`context`.
- **Pipeline de tiempo real** (cada pieza detrás de una clave de `DEFAULT_CONFIG`): `audio/bus.py` (`AudioBus`, un solo micrófono a 16 kHz en frames de 512) alimenta al wake word (`fast_wakeword.WakeWordFeeder`), a la grabación (`fast_recorder.record_from_bus`) y al vigilante de barge-in (`audio/barge_in.py`). El fin de turno lo decide `audio/endpointing.py`: `EnergyEndpointer` o `VadTurnEndpointer` (Silero `audio/vad.py` + Smart Turn `audio/turn.py`, que usa el log-mel en numpy de `audio/mel.py`). Las reglas puras de turnos están en `core/turnos.py` y el corte del texto para el TTS en `core/text_split.py`. Modelos en `models/` (no versionado).
- **Capa `audio/fast_*`**: `agent.py` usa `audio/fast_stt.py` (`FastWhisperSTT`, subclase de `stt_whisper.WhisperSTT`), `fast_wakeword.py`, `fast_recorder.py` y `fast_tts.py` (Piper persistente) en lugar de los módulos base. Al tocar audio, editar la variante `fast_*` que realmente se usa. STT corre contra un `whisper-server` persistente en `127.0.0.1:8178` con fallback a `whisper-cli`. Con `"stt_engine": "nemotron"` (`audio/stt_nemotron.py`, sherpa-onnx) el texto se calcula **mientras se graba**: `record_from_bus` le pasa los frames a un `TranscriptorEnVivo` desde `nemotron_margen_ms` antes de la voz (con más audio previo Nemotron se equivoca el doble); whisper queda para confirmaciones y de respaldo.
- **LLM** (`llm/`): `client.ollama_chat_safe` añade `think=False` para familias de modelos en `THINKING_MODEL_HINTS` (evita latencias enormes); `agent.py` tiene además su propia lista `_EXTENDED_THINKING_HINTS`. `prompts.py` define system prompt base + few-shots de tool calling; `build_system_prompt` en `agent.py` los combina con los tools registrados.

### Sistema de tools (`tools/`)

Flujo de una petición: `_try_tool_shortcuts` primero intenta `tools.match_shortcut(texto)` (regex determinístico, porque los modelos de 1-3B eligen mal los tools); si no hay match, se pasa al LLM con `TOOLS` como tools nativos de Ollama. Ambos caminos terminan en `execute_tool` → `_handle_tool_result`.

- `registry.py`: registro central (schemas, handlers, alias, atajos). Las frases se comparan en minúsculas y sin tildes (`_fold` preserva 1:1 las posiciones para extraer argumentos del texto original). Si varios atajos coinciden gana el **más específico** (más texto literal, menos `{huecos}`), no el primero cargado. Re-registrar un nombre reemplaza el anterior.
- `decorator.py` (`@tool`): construye el schema desde la firma de la función; los `{huecos}` de `frases` llegan como kwargs; un parámetro `context` recibe la GUI; convierte tipos anotados (`int`/`float`/`bool`). El valor de retorno se envuelve en `SAY::` (se dice tal cual, sin pasar por el LLM) salvo que ya tenga forma `MAYUS::` o sea un código especial.
- `loader.py`: auto-carga `tools/mis_tools/*.py` (ignora `_*.py`; un archivo roto se reporta y no tumba al agente) y `tools.yaml` (acciones `abrir_url` / `comando`, este último sin shell).
- `tools/__init__.py` importa los módulos built-in (`system_tools`, `system_enhancements`, `web_search`, `vision`, `telephony`) para que se registren. `system_enhancements.py` re-registra `calculate`/`get_time`/`battery_status` con versiones mejoradas.
- **Protocolo de resultados** (manejado en `BotGUI._handle_tool_result`): `SAY::texto`, `CONFIRM_ACTION::<acción>` (apagar/reiniciar/suspender piden "sí" verbal dentro de una ventana de tiempo), `IMAGE_CAPTURE_TRIGGERED` (captura cámara y re-llama con el modelo de visión), `INVALID_ACTION`, `SEARCH_EMPTY`, `SEARCH_ERROR`, más prefijos legados `TIME_RESULT::`, `CALC_RESULT::`, etc. Tools nuevos deben usar `SAY::` (o simplemente retornar texto vía `@tool`), sin tocar `agent.py`.
- `"generic_tools_enabled": false` en `config.json` desactiva `mis_tools/` + `tools.yaml` + los atajos genéricos y vuelve a los atajos fijos legados de `deep_research`/`open_youtube`. Mantener ese camino funcionando.

## Notas

- Rutas relativas (`config.json`, `./wakeword.onnx`, `./whisper.cpp/...`, `sounds/`, `faces/`): el agente asume que el CWD es la raíz del repo (lo garantiza `start_agent.sh`).
- `config.json` sí está versionado; `memory.json`, `tv_token.txt` (credencial de la TV Samsung) y `config.json.save*` están en `.gitignore`.
- **No escuchar sin wake word en esta casa:** Silero detecta «voz» (TV, gente) 4–10 veces por minuto en el ambiente. Por eso `follow_up_seconds` está en 0. Tampoco poner pre-roll tras el wake word: el audio previo es «bmo» y el endpointer cierra el turno con él.
- **Barge-in apagado por defecto:** con parlantes y sin `aec_enabled`, el vigilante oye a BMO (voz y sonidos de «pensando») y lo interrumpe solo. El vigilante guarda sus activaciones en `<wake_word_save_activations>/barge`.
- **No poner marcas en la memoria del LLM** (como «[interrumpido]»): el modelo de 3B las copia como respuesta.
- `models/` y `logs/` no están versionados (los logs contienen lo que dice el usuario).
- `check_whatsapp`/`send_whatsapp` son stubs y el servidor de teléfono (`phone_server_*`, `_start_phone_server`) no está implementado.
- `tools/mis_tools/control_tv.py` controla una TV Samsung por red local (WebSocket `samsungtvws`, Wake-on-LAN, DIAL en :8080); IP/MAC fijas al inicio del archivo.
