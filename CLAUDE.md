# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Proyecto: BMO, asistente de voz local (wake word → whisper.cpp → Ollama con tool calling → Piper TTS) con GUI tkinter animada. Fork personal de brenpoly/be-more-agent, adaptado a Linux x86_64 + Vulkan. Código, comentarios, commits y README están en español: mantener ese idioma.

## Comandos

```bash
./start_agent.sh                      # arranque real: activa venv, exporta LD_LIBRARY_PATH de whisper.cpp/build/bin, corre agent.py
ollama serve &                        # Ollama NO se inicia solo; requerido antes de arrancar

python check_tools.py                 # prueba frases-atajo sin micrófono/GUI/Ollama (dry-run)
python check_tools.py "pon X en youtube" "abre spotify"
python check_tools.py --run "abre univalle"   # ejecuta el handler de verdad

python benchmarks/benchmark_models.py   # latencia/precisión de modelos LLM
python benchmarks/benchmark_tools.py    # fidelidad del LLM eligiendo tools (usa TOOLS/prompts reales de tools/ y llm/)
python benchmarks/benchmark_whisper.py  # STT CPU vs Vulkan
```

No hay suite de tests ni linter configurado. `check_tools.py` es la verificación rápida para cambios en `tools/`; cualquier cambio en audio/LLM/GUI solo se valida corriendo el agente.

`setup.sh` es legado de Raspberry Pi y no refleja la instalación actual. `whisper.cpp/`, `piper/`, `venv/` no están versionados.

## Arquitectura

- **`agent.py`** concentra la GUI (`BotGUI`, tkinter) y la orquestación del pipeline (`safe_main_execution` → wake word/PTT → grabar → transcribir → `chat_and_respond`). Lee `config.json` al importarse (`CURRENT_CONFIG`, mezclado con `DEFAULT_CONFIG`, que es la lista completa de claves). El acoplamiento GUI/orquestador es deliberado (ver README); los módulos de `audio/`, `llm/`, `core/`, `tools/` no importan `agent.py` y reciben la instancia de la GUI como `ctx`/`context`.
- **Capa `audio/fast_*`**: `agent.py` usa `audio/fast_stt.py` (`FastWhisperSTT`, subclase de `stt_whisper.WhisperSTT`), `fast_wakeword.py`, `fast_recorder.py` y `fast_tts.py` (Piper persistente) en lugar de los módulos base. Al tocar audio, editar la variante `fast_*` que realmente se usa. STT corre contra un `whisper-server` persistente en `127.0.0.1:8178` con fallback a `whisper-cli`.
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
- `check_whatsapp`/`send_whatsapp` son stubs y el servidor de teléfono (`phone_server_*`, `_start_phone_server`) no está implementado.
- `tools/mis_tools/control_tv.py` controla una TV Samsung por red local (WebSocket `samsungtvws`, Wake-on-LAN, DIAL en :8080); IP/MAC fijas al inicio del archivo.
