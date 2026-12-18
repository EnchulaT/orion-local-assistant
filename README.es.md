# Orión: asistente de voz local en español para equipos modestos

[English](README.md) · **Español**

Orión es un asistente de voz y automatización que corre **entero en tu computador**. Lo despiertas con la voz, le hablas en español y responde con voz, sin enviar tu micrófono a ningún servidor. Está pensado para portátiles comunes, **sin GPU dedicada y con menos de 8 GB de RAM libres**.

Además de conversar, controla tu equipo y tu casa: abre apps, pone recordatorios que entienden «mañana a las 3» o «cuando vuelva», busca en internet, controla una TV Samsung, recuerda lo que le cuentas y hace encargos en segundo plano («revisa el disco y me avisas»).

```mermaid
flowchart LR
    MIC[Micrófono] --> BUS[AudioBus<br/>16 kHz, un solo stream]
    BUS --> WW[Palabra de despertar<br/>openWakeWord + cabeza propia]
    BUS --> FT[Fin de turno<br/>Silero VAD + Smart Turn]
    BUS --> STT[Nemotron STT<br/>transcribe mientras hablas]
    STT --> AT{¿Atajo?}
    AT -- sí --> TOOLS[Herramientas<br/>recordatorios, apps, TV, búsqueda…]
    AT -- no --> ROUTER[Router LLM<br/>llama.cpp]
    ROUTER -- tool --> TOOLS
    ROUTER -- charla --> CHARLA[LLM de charla<br/>Tiny Aya 3B]
    ROUTER -- encargo --> TRAB[Cola de encargos<br/>Qwen3.5 4B, solo lectura]
    MEM[(Memoria larga<br/>SQLite + FTS5)] <--> CHARLA
    TOOLS --> TTS[Piper TTS<br/>frase por frase]
    CHARLA --> TTS
    TRAB --> AVISO[Aviso con ding-dong] --> TTS
```

## Números medidos

Medidos en un i5-12500H con 16 GB de RAM y gráfica integrada. Los informes están en [`benchmarks/results/`](benchmarks/results/).

| Qué | Resultado | Informe |
|---|---|---|
| Precisión del oído (WER, 150 grabaciones de validación, español de Colombia) | **6,40 %** | `docs/orion/PROGRESO.md` (C06, búsqueda voraz) |
| Orden («abre Spotify»): fin de tu voz → primer audio, mediana en caliente | **0,9 s** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Charla: fin de tu voz → primera frase hablada, mediana en caliente | **2,5 s** | ídem |
| Memoria de todo el sistema (Python + 3 modelos), pico | **2,9 GiB** | ídem |
| Costo de la memoria larga en el tiempo de respuesta | **+23 ms** | [`memoria.md`](benchmarks/results/memoria.md) |
| Pruebas automáticas (sin micrófono, GPU ni red) | **1681** | `tests/` |

## Qué tiene

| Parte | Con qué |
|---|---|
| Palabra de despertar | [openWakeWord](https://github.com/dscripka/openWakeWord) con una cabeza entrenada para tu voz; acepta varias palabras, cada una con su umbral |
| Fin de turno | [Silero VAD](https://github.com/snakers4/silero-vad) + [Smart Turn v3](https://github.com/pipecat-ai/smart-turn): distingue una pausa del final de la frase |
| Oído (STT) | Nemotron streaming en [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), transcribe **mientras** hablas; Parakeet de alternativa |
| Router y herramientas | Atajos determinísticos primero (los modelos de 1–3B eligen mal las herramientas) y luego un router pequeño en [llama.cpp](https://github.com/ggml-org/llama.cpp) |
| Charla | Tiny Aya Global 3B en su propio `llama-server`, con la memoria larga pegada al mensaje |
| Encargos | Un trabajador con Qwen3.5 4B y herramientas de solo lectura (disco, RAM, procesos, red, archivos) que avisa al terminar |
| Voz (TTS) | [Piper](https://github.com/OHF-Voice/piper1-gpl): sintetiza la frase siguiente mientras dice la actual |
| Interfaz | Una «culebrita» animada transparente en una esquina de la pantalla (GTK + WebKit + layer-shell), un tablero web y un portal HTTPS para el celular en tu red local |

**Herramientas incluidas:** recordatorios en lenguaje natural con avisos solo cuando estás frente al equipo, memoria larga («recuerda que…»), búsqueda web con varias fuentes gratuitas (DuckDuckGo, Google News, Wikipedia), clima, abrir cualquier app instalada, YouTube y Spotify, control de una TV Samsung por la red local, timers, calculadora, varias órdenes en una frase («prende la tele y abre YouTube») y apagar o suspender el equipo con confirmación por voz.

**Privacidad y seguridad:** todo el procesamiento es local (solo salen las búsquedas web que pidas). Cada herramienta tiene su nivel de permiso, las acciones peligrosas piden confirmación por voz, el aislamiento con bubblewrap para los comandos está en integración, y los logs, la memoria y las grabaciones nunca salen de tu disco (están en `.gitignore`).

## Instalación

Requisitos: Linux x86_64 (probado en Arch Linux con Hyprland y PipeWire), 8 GB de RAM, ~8 GB de disco y un micrófono. La gráfica integrada con Vulkan ayuda, pero no es obligatoria.

```bash
git clone https://github.com/EnchulaT/orion-local-assistant.git
cd orion-local-assistant
./instalar.sh          # paquetes, venv y modelos; se puede volver a correr
./start_agent.sh       # arranca Orión y deja un log por ejecución en logs/
```

Lo propio de tu máquina (micrófono, IP de la TV, ciudad) va en `config.local.json`, que git ignora. Todas las claves, con su valor por defecto, están en [`core/config.py`](core/config.py).

## Agregar herramientas

Un archivo en `tools/mis_tools/` se carga solo al arrancar:

```python
from tools.decorator import tool

@tool(descripcion="Abre la página de mi universidad",
      frases=["abre la u", "abre la página de la universidad"])
def abrir_universidad():
    import webbrowser
    webbrowser.open("https://www.ejemplo.edu.co")
    return "Listo, abrí la página."
```

Las `frases` se convierten en atajos (no pasan por el LLM). El esquema para el LLM sale de la firma de la función. También se pueden declarar acciones simples en `tools.yaml`.

## Desarrollo

```bash
./venv/bin/python -m pytest tests -q          # pruebas, sin micrófono ni GPU
python check_tools.py "pon lofi en youtube"   # qué herramienta atrapa una frase
python benchmarks/benchmark_turn.py           # fin de turno sobre el corpus
python benchmarks/benchmark_stt_corpus.py     # WER del STT
```

El estado del trabajo está en [`docs/orion/TAREAS.md`](docs/orion/TAREAS.md) y la evidencia de cada cambio en [`docs/orion/PROGRESO.md`](docs/orion/PROGRESO.md). La arquitectura está descrita en [`CLAUDE.md`](CLAUDE.md).

## Hoja de ruta

- **Estabilización (R01–R13, hecha):** aislamiento de herramientas, permisos, recordatorios con entrega confirmada, encargos, memoria, aceptación integrada.
- **En curso:** cancelación de eco con música y vídeo (R14), corpus de voz y vocabulario personal (R15–R16), elección de modelos (R19).
- **Siguiente:** instalador para **Windows** (audio por WASAPI en lugar de PipeWire, sin Hyprland) y empaquetado para que cualquiera con un portátil modesto pueda tener su asistente local en español.

## Créditos

Orión empezó como fork de [be-more-agent](https://github.com/brenpoly/be-more-agent) de [brenpoly](https://github.com/brenpoly), un agente de voz para Raspberry Pi. Desde entonces se reescribió casi por completo (pipeline de audio, STT, router, herramientas, memoria, encargos, interfaz y pruebas) y ya no usa nada del personaje original.

Usa [openWakeWord](https://github.com/dscripka/openWakeWord), [Silero VAD](https://github.com/snakers4/silero-vad), [Smart Turn](https://github.com/pipecat-ai/smart-turn), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Piper](https://github.com/OHF-Voice/piper1-gpl) y los modelos Nemotron (NVIDIA), Tiny Aya (Cohere Labs), Bonsai y Qwen.

## Licencia

MIT, ver [LICENSE](LICENSE).
