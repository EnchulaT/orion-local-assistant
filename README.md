# Be More Agent (BMO) 🤖

**Agente de inteligencia artificial conversacional, local y de baja latencia, con reconocimiento de voz, visión, herramientas (tool calling) y una interfaz de escritorio animada.**

> ⚠️ Proyecto personal en desarrollo activo. Pensado y probado en Linux x86_64 de escritorio (no Raspberry Pi, a pesar del origen del nombre).

---

## 🌟 Descripción general

Be More Agent corre **100% local y offline** (salvo las búsquedas web explícitas que pidas). Combina:

- **Oído:** wake word offline (`openWakeWord`) + transcripción con `whisper.cpp` acelerado por Vulkan, corriendo como servidor persistente para latencia mínima.
- **Cerebro:** LLM local vía `ollama`, con *native tool calling* (13 herramientas).
- **Voz:** síntesis neuronal offline con `piper`.
- **Ojos:** captura de cámara (OpenCV) + modelo de visión (`moondream` por defecto).
- **Cuerpo:** interfaz de escritorio en `tkinter` con animaciones por estado (Idle, Listening, Thinking, Speaking, Error, Warmup).

---

## 🏗️ Estructura del proyecto

```
be-more-agent/
├── agent.py                  # BotGUI: orquestación del pipeline (turnos, tools, LLM); la pantalla va a una «vista»
├── config.json                # Configuración (versionada; los defaults completos están en DEFAULT_CONFIG de core/config.py)
├── start_agent.sh             # Arranque: activa venv, fija LD_LIBRARY_PATH de whisper.cpp, corre agent.py y guarda el log en logs/
├── gui/ventana_tk.py           # VistaTk: la ventana tkinter clásica (con "interfaz": "tk" o si la cara no arranca)
├── cara/                      # La cara pixel art de BMO (la otra vista; ventana WebKitGTK aparte + atajos)
├── core/                      # Utilidades centrales, sin dependencias de audio/GUI
│   ├── config.py               #   DEFAULT_CONFIG (todas las claves) + load_config()
│   ├── camara.py               #   Foto de la webcam (V4L2) para el modelo de visión
│   ├── state.py                #   Máquina de estados (BotStates: IDLE, LISTENING, THINKING...)
│   ├── timing.py               #   step_timer: logging de duración de cada paso del pipeline
│   ├── latency.py              #   Marcas [LAT] de latencia por turno
│   ├── turnos.py               #   Reglas puras: disparador del turno, barge-in, memoria interrumpida, frase puente
│   └── text_split.py           #   Corte del texto del LLM en fragmentos para el TTS
├── audio/                     # Subsistema de audio, desacoplado de la GUI (recibe `ctx` como parámetro)
│   ├── device_utils.py         #   Resolución de dispositivo de entrada y sample rate
│   ├── bus.py                  #   AudioBus: un solo flujo de micrófono (16 kHz, frames de 32 ms) con pre-roll
│   ├── fast_wakeword.py        #   Wake word sobre el bus (+ PTT)
│   ├── fast_recorder.py        #   Grabación del turno desde el bus
│   ├── fast_tts.py             #   Piper persistente, efectos de sonido y cola del TTS
│   ├── transcripcion.py        #   Qué motor transcribe cada turno (Nemotron en vivo, Parakeet, whisper de respaldo)
│   ├── wakeword_head.py        #   Cabeza personal del wake word («bmo») sobre openWakeWord
│   ├── endpointing.py          #   Fin de turno: por energía o con Silero VAD + Smart Turn
│   ├── vad.py, mel.py, turn.py #   Silero VAD, log-mel de Whisper en numpy y Smart Turn (ONNX, sin torch)
│   ├── barge_in.py             #   Vigilante que interrumpe a BMO mientras habla
│   ├── frases_cache.py         #   Frases fijas que se pre-sintetizan al arrancar
│   ├── stt_parakeet.py, stt_nemotron.py  #   STT alternativos (sherpa-onnx); Nemotron transcribe mientras grabas
│   └── stt_whisper.py           #   WhisperSTT: whisper-server persistente (decodificación rápida) con fallback a whisper-cli
├── llm/                       # Todo lo relacionado al modelo de lenguaje
│   ├── prompts.py               #   System prompt base, few-shots de tool-calling y prompts de resumen
│   ├── contexto.py              #   preparar_llm(): tools + few-shots + system prompt (agente y benchmarks)
│   ├── opciones.py              #   Opciones de Ollama (temperatura, tokens, hilos)
│   ├── stream_hablado.py        #   Del stream del LLM a la voz, frase por frase
│   ├── client.py                #   Wrapper sobre ollama.chat() (keep_alive y `think=` por modelo)
│   └── memory.py                #   Carga/guardado de memory.json
├── tools/                     # Catálogo de herramientas (tool calling nativo de Ollama)
│   ├── registry.py              #   Registro central: get_tools() / match_shortcut() / execute_tool()
│   ├── resultados.py            #   Qué hace el agente con lo que devuelve un tool (SAY::, CONFIRM_ACTION::…)
│   ├── decorator.py             #   @tool: arma schema + atajos a partir de una función (ver "Cómo añadir un tool")
│   ├── loader.py                #   Auto-descubrimiento de tools/mis_tools/*.py y tools.yaml
│   ├── system_tools.py          #   get_time, calculate, battery_status, set_timer, system_shutdown/reboot/suspend
│   ├── web_search.py            #   search_web, deep_research, open_youtube
│   ├── vision.py                #   capture_image
│   ├── telephony.py             #   check_whatsapp, send_whatsapp (⚠️ stubs, ver Roadmap)
│   └── mis_tools/                #   Tools propios con @tool; soltar un .py aquí basta, no hay que editar nada más
├── tools.yaml                 # Tools sin Python (abrir URL / lanzar comando); ver "Cómo añadir un tool"
├── check_tools.py             # Prueba frases-atajo sin micrófono ni arrancar el agente completo (ver abajo)
├── tests/                      # pytest (sin micrófono, GUI ni Ollama): ./venv/bin/python -m pytest tests -q
├── scripts/                    # descargar_modelos.sh, listar_voces_es.py, generar_fixture_mel.py
├── config/pipewire/           # Cancelación de eco (ver «Cancelación de eco»)
├── models/                     # Modelos ONNX descargados (no versionado): scripts/descargar_modelos.sh
├── logs/                       # Un log por ejecución (no versionado: contiene lo que dices)
├── benchmarks/                 # Medición de latencia/precisión de modelos y herramientas
│   ├── benchmark_models.py, benchmark_tools.py, benchmark_whisper.py
│   ├── benchmark_turn.py        #   Fin de turno sobre el corpus de voz (energía vs VAD)
│   ├── benchmark_stt_corpus.py  #   WER y latencia: whisper vs Parakeet
│   ├── benchmark_llm_ttft.py    #   Tiempo al primer token del LLM (CPU vs Vulkan)
│   ├── corpus/                  #   50 frases grabadas del usuario (versionadas)
│   └── results/                 #   Resultados
├── sounds/, faces/, voices/    # Assets: efectos de sonido, frames de animación, modelos de voz Piper
├── piper/                      # Binario de Piper TTS (no versionado, se descarga aparte)
└── whisper.cpp/                # Fuente + build de whisper.cpp (no versionado — ver Instalación)
```

**Nota de arquitectura:** los módulos de `audio/`, `llm/`, `core/` y `tools/` son funciones puras o reciben el contexto (`ctx`) como parámetro explícito — no dependen de `agent.py` ni de Tkinter. `agent.py` es el orquestador (turnos, tools, LLM) y lo que se muestra va a una **vista** con una interfaz chica (`estado`, `respuesta`, `buscar`, `timer`…): la cara (`cara/cliente.py`) o la ventana tkinter (`gui/ventana_tk.py`). Importar `agent.py` no tiene efectos (eso lo hace `preparar()` al arrancar), así que su turno se prueba en `tests/test_agent.py`. Tkinter sigue siendo el bucle principal (todo usa `master.after`); exponer el agente sin ventana (por HTTP, por ejemplo) pasaría por una vista nueva y por cambiar ese bucle.

---

## 🧩 Herramientas disponibles (tool calling)

| Herramienta | Disparador típico | Descripción |
|---|---|---|
| `get_time` | "¿Qué hora es?" | Hora local del sistema |
| `calculate` | "Calcula 25 por 48" | Evaluación segura de expresiones aritméticas |
| `battery_status` | "¿Cuánta batería te queda?" | Lee `/sys/class/power_supply` |
| `set_timer` | "Pon un timer de 5 minutos" | Temporizador en segundo plano, avisa por voz |
| `search_web` | "Busca quién ganó el partido" | Búsqueda rápida (DuckDuckGo vía `ddgs`) |
| `deep_research` | "Investiga a fondo sobre..." | Rastrea varias fuentes y extrae texto completo (`trafilatura`) |
| `open_youtube` | "Pon música en YouTube" | Abre el navegador con la búsqueda indicada |
| `capture_image` | "¿Qué estoy sosteniendo?" | Captura un frame de cámara y consulta al modelo de visión |
| `system_shutdown` / `system_reboot` / `system_suspend` | "Apaga el computador" | Pide confirmación verbal antes de ejecutar |
| `check_whatsapp` / `send_whatsapp` | "¿Tengo mensajes de WhatsApp?" | ⚠️ **Actualmente son stubs** — responden que la función no está conectada todavía. Ver Roadmap. |

---

## ➕ Cómo añadir un tool

Antes, un tool nuevo tocaba tres lugares a mano: su schema/handler en `tools/`, un atajo por regex escrito en `agent.py`, y una lista de prefijos `*_RESULT::`/`*_ERROR::` duplicada en dos funciones de `agent.py` para que la respuesta se dijera tal cual sin pasarla por el LLM. Ahora todo eso viaja con el tool y `agent.py` es genérico: cualquier resultado que empiece con `SAY::` se dice directo, sin tocar ese archivo.

Dos formas, de más a menos trabajo:

**1. Con Python — un archivo en `tools/mis_tools/`** (se carga solo al arrancar; no hay que registrar nada en otro lado):

```python
# tools/mis_tools/univalle.py
import webbrowser
from tools import tool

@tool(
    descripcion="Abre la página de la Univalle",
    frases=["abre univalle", "abre la página de la univalle"],
)
def abrir_univalle():
    webbrowser.open("https://www.univalle.edu.co")
    return "Listo, abrí la página de la Univalle."
```

Lo que la función devuelve es lo que BMO dice en voz alta. Un tool con parámetro usa `{huecos}` en las frases (p. ej. `frases=["pon {consulta} en spotify"]`) y recibe `consulta` como argumento; si la función declara un parámetro `context`, recibe la instancia del agente. Ver `tools/mis_tools/ejemplos.py` como plantilla.

**2. Sin Python — una entrada en `tools.yaml`** (abrir una URL o lanzar un comando; requiere `pip install pyyaml`):

```yaml
tools:
  - nombre: abrir_github
    descripcion: Abre GitHub en el navegador
    frases: ["abre github", "abrir github"]
    abrir_url: https://github.com
    respuesta: Listo, abrí GitHub.
```

Ver los ejemplos comentados dentro de `tools.yaml` para el caso con `{huecos}` y con `comando` (se lanza sin shell, así que lo dicho por voz nunca se interpreta como comando).

**Probar sin micrófono:**

```bash
python check_tools.py                              # corre frases de ejemplo
python check_tools.py "pon bad bunny en youtube"    # tus propias frases
python check_tools.py --run "abre univalle"         # ejecuta el handler de verdad, no solo el match
```

Muestra qué tools se cargaron, todos los atajos registrados (los propios y los de `system_tools`/`web_search`/`telephony`), y si cada frase matchea y con qué argumentos — sin esperar el arranque en frío del agente completo.

Todo este sistema se apaga con `"generic_tools_enabled": false` en `config.json`, que revierte exactamente al comportamiento anterior (atajos fijos de `deep_research`/`open_youtube` en `agent.py`, sin cargar `mis_tools/` ni `tools.yaml`) por si algo se rompe.

---

## 📺 Control de la TV Samsung (`tools/mis_tools/control_tv.py`)

BMO puede controlar una TV Samsung Tizen por la red local (nada sale a internet):
"prende / apaga la tele", "abre Netflix / YouTube / Jellyfin en la tele",
"sube / baja el volumen de la tele (5)" y "pon el volumen de la tele en 20".

- Ajusta `TV_IP` y `TV_MAC` al inicio del archivo. Probado en una UN60AU8000KXZL.
- La primera tecla enviada hace que la TV muestre un cuadro "¿Permitir?" para el
  cliente "BMO"; el token queda en `tv_token.txt` (ignorado por git, es una credencial).
- Prender usa Wake-on-LAN: activa "Encender con móvil" en la TV (Ajustes → General → Red → Configuración de experto).
- En esta TV el comando WebSocket de abrir apps no funciona; Netflix y YouTube se abren por DIAL (HTTP :8080).
  Jellyfin (instalado por sideload) la TV no deja lanzarlo desde red: BMO lo intenta y avisa si no abrió.
- La API local no da el volumen actual: "volumen en X" baja a 0 y sube X pasos (tarda unos 10-15 s).
- `tools/registry.py`: si varios atajos coinciden gana el más específico, por eso
  "abre youtube en la tele" no abre YouTube en el navegador de la laptop.

## 🛠 Requisitos

- Linux x86_64 (probado en Arch Linux). iGPU o GPU con soporte Vulkan recomendado para STT en baja latencia.
- Python 3.10+, 8 GB RAM mínimo (16 GB+ recomendado).
- [Ollama](https://ollama.com/) corriendo en segundo plano — **no se inicia solo**, revisa con `ollama list` antes de arrancar el agente.
- [whisper.cpp](https://github.com/ggerganov/whisper.cpp) compilado con soporte Vulkan.
- [Piper TTS](https://github.com/rhasspy/piper) binario en `./piper/`.

---

## 🚀 Instalación

```bash
git clone <tu-repo> be-more-agent
cd be-more-agent

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Modelos de Ollama usados por defecto en config.json
ollama pull granite4.1:3b
ollama pull moondream

# whisper.cpp con aceleración Vulkan
git clone https://github.com/ggerganov/whisper.cpp
cd whisper.cpp
cmake -B build -DGGML_VULKAN=1
cmake --build build --config Release -j --target whisper-server whisper-cli
cd ..
# Descarga el modelo que uses en config.json → stt_model, ej:
# bash whisper.cpp/models/download-ggml-model.sh large-v3-turbo

# Piper TTS: descarga el binario y colócalo en ./piper/piper,
# más el modelo de voz (.onnx + .json) en ./voices/
```

Ajusta `config.json` (ya versionado en el repo) a tu máquina: modelos, dispositivo de audio, rutas. `config.json.save` es un backup local ignorado por git, no una plantilla de ejemplo.

**Arranque:**
```bash
ollama serve &          # si no está corriendo ya
./start_agent.sh
```

> ⚠️ `wakeword.onnx` vive suelto en la raíz del repo (no en `assets/models/`) y está versionado en git — es el modelo original que carga `audio/wakeword_head.cargar_detector` (vía `WAKE_WORD_MODEL` en `agent.py`) si no hay cabeza personal. Moverlo es seguro pero no se hizo en este refactor para no tocar más de lo necesario.

> `setup.sh` es un script heredado de una versión anterior orientada a Raspberry Pi (`apt`, descarga de Piper para `aarch64`) y no refleja el flujo de instalación actual en x86_64/Vulkan descrito arriba.

---

## ⚙️ Configuración

`config.json` sí está versionado (ten cuidado al commitear si pones ahí datos sensibles de tu máquina, como nombres de contacto de WhatsApp). Claves más relevantes — la lista completa de defaults está en `DEFAULT_CONFIG` dentro de `agent.py`:

```json
{
  "text_model": "granite4.1:3b",
  "vision_model": "moondream",
  "voice_model": "piper/es_MX-claude-high.onnx",
  "input_device": null,
  "stt_model": "./whisper.cpp/models/ggml-large-v3-turbo.bin",
  "stt_language": "es",
  "deep_research_enabled": true,
  "generic_tools_enabled": true
}
```

`generic_tools_enabled` es el interruptor maestro del sistema de tools descrito en "➕ Cómo añadir un tool" — en `false` vuelve al comportamiento anterior sin tocar código.

Claves del modo «tiempo real» (todas con comentario en `DEFAULT_CONFIG`):

| Clave | Por defecto | Qué hace |
|---|---|---|
| `audio_bus` | `true` | Un solo flujo de micrófono para wake word, grabación y barge-in |
| `endpointing` | `"vad"` | Fin de turno con Silero VAD + Smart Turn (`"energia"` = método anterior) |
| `vad_min_silence_ms`, `turn_threshold` | 350, 0.7 (en `config.json`) | Silencio para consultar a Smart Turn y su umbral |
| `barge_in` | `"off"` | Interrumpir a BMO mientras habla (`solo_wakeword`, `audifonos`, `parlantes`). Con parlantes necesita `aec_enabled`: si no, BMO se oye y se interrumpe solo |
| `follow_up_seconds` | `0` | Escuchar sin wake word tras responder. Apagado: con TV o gente en casa, BMO les responde |
| `tts_first_chunk_words` | `6` | El primer fragmento puede cortarse en una coma para hablar antes |
| `bridge_after_ms` | `0` | Frase de espera («A ver…») si el LLM tarda. Apagada: sonaba en cada turno, encima de los sonidos de «pensando» |
| `voice_speaker` | `null` | Hablante en voces Piper multi-hablante |
| `stt_engine` | `"whisper"` | `"parakeet"` para usar Parakeet (whisper queda de respaldo) |
| `aec_enabled`, `output_device` | `false`, `null` | Cancelación de eco con PipeWire |

### 🔇 Cancelación de eco (parlantes)

Para interrumpir a BMO con la voz mientras habla por los **parlantes** (`"barge_in": "parlantes"`), el micrófono no debe oír la propia voz de BMO. PipeWire trae un cancelador de eco (WebRTC) que se activa así:

```bash
mkdir -p ~/.config/pipewire/pipewire.conf.d
cp config/pipewire/bmo-echo-cancel.conf ~/.config/pipewire/pipewire.conf.d/
systemctl --user restart pipewire pipewire-pulse
pactl list short sources | grep bmo_ec_source   # debe aparecer
```

Luego, en `config.json`:

```json
{ "aec_enabled": true, "barge_in": "parlantes" }
```

Con `aec_enabled`, el agente lee el micrófono de `bmo_ec_source` y saca todo su audio (voz, efectos y sonidos de «pensando») por `bmo_ec_sink`, a través del dispositivo `pulse`.

⚠️ El cancelador solo quita **el audio de BMO**. La TV, la radio o la gente hablando en la casa no se cancelan: los modos de barge-in por voz (`audifonos`, `parlantes`) los toman como si fueras tú. Con audífonos no hace falta nada de esto.

---

## 📊 Benchmarks

```bash
python benchmarks/benchmark_models.py   # latencia y precisión de modelos de lenguaje
python benchmarks/benchmark_tools.py    # fidelidad del LLM al invocar herramientas
python benchmarks/benchmark_whisper.py  # velocidad de transcripción CPU vs. Vulkan
python benchmarks/benchmark_turn.py     # fin de turno sobre el corpus (energía vs VAD + Smart Turn)
python benchmarks/benchmark_stt_corpus.py  # WER whisper vs Parakeet (con BMO cerrado)
python benchmarks/benchmark_llm_ttft.py --etiqueta cpu  # TTFT del LLM (con BMO cerrado)
```

Resultados en `benchmarks/results/`.

---

## 🗺️ Roadmap / Deuda técnica conocida

- **Puente de teléfono (`phone_server`):** hay configuración (`phone_server_enabled`, `phone_server_port`) y un import condicional de Flask en `agent.py`, pero el servidor HTTP en sí (`_start_phone_server`) **todavía no está implementado**. No asumas que el micrófono remoto o el webhook de WhatsApp funcionan.
- **WhatsApp:** `check_whatsapp` y `send_whatsapp` son *stubs* seguros (no lanzan error, pero tampoco hacen nada real todavía).
- **Separación GUI / orquestador:** `chat_and_respond` y la lógica de la ventana siguen acopladas en `agent.py` por diseño (ver nota de arquitectura arriba). Separarlas de verdad es el siguiente paso si se quiere exponer el agente sin abrir la GUI (servidor, CLI, llamadas remotas).

---

## 🙏 Créditos

Este proyecto es un fork personal de [**be-more-agent**](https://github.com/brenpoly/be-more-agent), creado por [**brenpoly**](https://github.com/brenpoly). La idea original, el pipeline base (wake word → STT → LLM → TTS), las animaciones de caras, los efectos de sonido y el concepto de agente local inspirado en BMO son obra suya. Esta versión reorganiza el código en módulos y lo adapta a Linux x86_64 con Vulkan.

*Fan project sin fines comerciales:* "BMO" y Adventure Time son marcas y derechos de Cartoon Network y Warner Bros. Discovery. Este proyecto no está afiliado, respaldado ni patrocinado por ellos.

---

## 📄 Licencia

Código bajo licencia MIT, copyright © 2026 brenpoly. Ver [LICENSE](LICENSE).
