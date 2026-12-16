# BMO: asistente de voz local para Linux 🎮

[English](README.en.md) · **Español**

Le dices «BMO», le hablas en español y te responde con voz. Además prende la tele, busca en internet, pone timers y abre apps. Todo corre **en tu computador**: el micrófono no sale de tu casa (salvo las búsquedas web que le pidas).

```
«BMO» → wake word → grabación con fin de turno inteligente → transcripción mientras hablas
      → LLM local con herramientas (Ollama) → voz neuronal (Piper), frase por frase
```

En un portátil con i5-12500H, 16 GB de RAM y la gráfica integrada (Iris Xe, por Vulkan), desde que terminas de hablar: el texto está listo en ~0,6 s, un comando («pon un timer…») responde en ~1 s y una pregunta que pasa por el LLM empieza a sonar en 3–5 s (mediana, medido en los logs de uso real). No necesita una GPU dedicada.

> Es un fork personal de [brenpoly/be-more-agent](https://github.com/brenpoly/be-more-agent) (pensado para Raspberry Pi), adaptado a Linux x86_64 de escritorio. Ver [Créditos](#créditos).

---

## Qué tiene

| Parte | Con qué | Notas |
|---|---|---|
| Wake word | openWakeWord + una «cabeza» entrenada con tu voz | Sin cabeza usa el modelo original (`wakeword.onnx`) |
| Fin de turno | Silero VAD + Smart Turn v3 | Sabe si hiciste una pausa o si terminaste de hablar |
| Oído (STT) | Nemotron 3.5 streaming (sherpa-onnx) | Transcribe **mientras** hablas; whisper.cpp queda de respaldo |
| Cerebro | Ollama, `granite4.1:3b` por defecto | Con *tool calling*; las frases comunes van por atajos sin pasar por el LLM |
| Voz | Piper (`es_MX-claude-high`) | O una voz entrenada por ti (ver [Voz propia](#opcional-una-voz-propia)) |
| Cara | Ventana pixel art (GTK + WebKit) | Se puede cambiar por una ventana tkinter clásica |
| Ojos | Webcam + `moondream` | «BMO, ¿qué tengo en la mano?» |

**Herramientas incluidas:** hora, calculadora, batería, timers, búsqueda web (DuckDuckGo) e investigación a fondo, YouTube, cámara, apagar/reiniciar/suspender el equipo (con confirmación por voz) y control de una TV Samsung por la red local. Agregar las tuyas es un archivo de Python o unas líneas de YAML ([cómo](#agregar-herramientas)).

---

## Instalación

### Requisitos

- Linux x86_64. Probado en **Arch Linux** (Omarchy/Hyprland); el instalador también trae la lista de paquetes para Debian/Ubuntu y Fedora, sin probar.
- 16 GB de RAM recomendados (8 GB alcanzan justo), ~8 GB libres en disco.
- Micrófono. Mejor si tienes audífonos o parlantes con [cancelación de eco](#cancelación-de-eco).
- Opcional: GPU con Vulkan (sirve la integrada de Intel/AMD). Sin Vulkan funciona igual, con el LLM un poco más lento.

### Paso a paso

```bash
git clone https://github.com/EnchulaT/be-more-agent-personal.git bmo
cd bmo
./instalar.sh
```

`instalar.sh` se puede volver a correr cuando quieras: lo que ya está, lo salta. Hace esto:

1. **Paquetes del sistema** (te muestra el comando y pide confirmación antes de usar `sudo`): Python con tkinter, compilador y cmake, ffmpeg, PortAudio, Vulkan + `glslc`, GTK3 + WebKit2GTK 4.1 + PyGObject.
2. **Entorno de Python** en `venv/` con `requirements.txt`.
3. **whisper.cpp**: clona la última versión y la compila con Vulkan si tu equipo lo tiene (`--cpu` para no usarlo).
4. **Modelos** (`scripts/descargar_modelos.sh`, ~2,9 GB): Silero VAD, Smart Turn, Nemotron, whisper large-v3-turbo y la voz de Piper.
5. **Ollama**: baja `granite4.1:3b` y, si quieres, `moondream` para la cámara. Si no tienes Ollama, te dice cómo instalarlo: en Arch, `sudo pacman -S ollama-vulkan`; en otras distros, <https://ollama.com/download>.
6. Un acceso directo «BMO» en el menú de aplicaciones, y al final corre las pruebas (`pytest`).

Si prefieres instalar los paquetes del sistema a mano, usa `./instalar.sh --sin-sistema`.

### Arrancar

```bash
./start_agent.sh
```

Arranca Ollama si no está corriendo (con Vulkan; `BMO_OLLAMA_VULKAN=0 ./start_agent.sh` lo arranca en CPU), abre la cara de BMO abajo a la izquierda y guarda un log de cada ejecución en `logs/`. La primera vez tarda un poco más mientras carga los modelos.

Di **«BMO»**, espera el sonido y habla. Por ejemplo:

- «¿qué hora es?» · «pon un timer de cinco minutos» · «cuánto es 25 por 48»
- «busca quién ganó el partido de anoche» · «pon lofi en youtube»
- «¿qué estoy sosteniendo?» (con la cámara y `moondream`)
- «apaga el computador» (pide un «sí» antes de hacerlo)

---

## Configuración

Hay dos archivos:

- **`config.json`**: la configuración del proyecto. Está versionado, así que **no pongas nada personal ahí**.
- **`config.local.json`**: lo de *tu* máquina. Va encima de `config.json` y git lo ignora. Lo crea el instalador, vacío.

Todas las claves, con su valor por defecto y un comentario, están en `DEFAULT_CONFIG` en [`core/config.py`](core/config.py). Las que más vas a tocar:

```json
{
  "input_device": "nombre o número del micrófono",
  "text_model": "granite4.1:3b",
  "voice_model": "piper/es_MX-claude-high.onnx",
  "interfaz": "cara",
  "wake_word_threshold": 0.8,
  "tv_ip": "192.168.1.50",
  "tv_mac": "aa:bb:cc:dd:ee:ff"
}
```

- **Micrófono**: con `input_device: null` usa el predeterminado del sistema. Para ver los que hay: `./venv/bin/python -m sounddevice`.
- **Interfaz**: `"cara"` (por defecto) o `"tk"` para la ventana clásica. Si la cara no puede arrancar, BMO usa la ventana tkinter solo.
- **Otro modelo de lenguaje**: cualquier modelo de Ollama con *tools*. Los de 3–4B responden rápido en CPU; uno más grande razona mejor, pero tarda más.
- **STT**: `"stt_engine"` puede ser `"nemotron"` (por defecto), `"parakeet"` (`bash scripts/descargar_modelos.sh --parakeet`) o `"whisper"`.

### La cara y los atajos (Hyprland)

La cara es un proceso aparte (`cara/ventana.py`) que usa el **Python del sistema** (trae `gi`; el venv no). Para que flote abajo a la izquierda sin quitarte el foco y tener atajos de teclado, incluye [`cara/hyprland.conf`](cara/hyprland.conf) desde tu `~/.config/hypr/hyprland.conf`, **cambiando la ruta del repo** en ese archivo si lo clonaste en otro lugar:

```
source = ~/ruta/a/bmo/cara/hyprland.conf
```

| Atajo | Qué hace |
|---|---|
| `SUPER+ALT+B` | Hablar sin decir «BMO» |
| `SUPER+ALT+I` | Interrumpir a BMO |
| `SUPER+ALT+H` | Esconder o mostrar la cara |

En otros escritorios la cara funciona igual, como ventana normal. Para los atajos, asigna en tu escritorio una tecla que corra `python3 /ruta/a/bmo/cara/control.py ptt` (o `interrumpir`, o `esconder`). Para ver la cara sola, sin el agente: `python3 cara/ventana.py --demo`.

### Cancelación de eco

Si BMO habla por parlantes, el micrófono lo oye. PipeWire trae un cancelador de eco que se activa así:

```bash
mkdir -p ~/.config/pipewire/pipewire.conf.d
cp config/pipewire/bmo-echo-cancel.conf ~/.config/pipewire/pipewire.conf.d/
systemctl --user restart pipewire pipewire-pulse
pactl list short sources | grep bmo_ec_source   # debe aparecer
```

Después pon `"aec_enabled": true` en `config.local.json`. Si la fuente `bmo_ec_source` no existe, BMO avisa en el log y sigue sin cancelación. El cancelador usa como referencia lo que suena por la salida predeterminada (voz de BMO, música, vídeo); la TV externa y la gente que habla en la casa no se cancelan.

### Cosas que aprendimos a la mala

- **BMO solo escucha después del wake word.** Hay opciones para que siga escuchando tras responder (`follow_up_seconds`) o para interrumpirlo con la voz (`barge_in`), pero vienen apagadas: en una casa con TV, el detector de voz oye «voz» varias veces por minuto y BMO termina respondiéndole a la tele.
- **El umbral del wake word depende de tu voz y tu micrófono.** Si se activa solo, sube `wake_word_threshold`; si no te oye, bájalo o [entrena la cabeza con tu voz](#opcional-el-wake-word-con-tu-voz).

---

## Agregar herramientas

**Con Python**: un archivo en `tools/mis_tools/` se carga solo al arrancar.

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

Lo que la función devuelve es lo que BMO dice. Las `frases` son atajos: si lo que dijiste coincide, se ejecuta directo, sin pasar por el LLM (más rápido, y los modelos pequeños se equivocan eligiendo herramientas). Si no coincide, el LLM puede llamar a la herramienta por su descripción. Una frase con `{huecos}` (por ejemplo `"pon {consulta} en spotify"`) pasa `consulta` como argumento. La plantilla está en [`tools/mis_tools/ejemplos.py`](tools/mis_tools/ejemplos.py).

**Sin Python**: una entrada en `tools.yaml` para abrir una URL o lanzar un comando (sin shell, así que lo dicho por voz nunca se interpreta como comando). Necesita `pip install pyyaml`.

```yaml
tools:
  - nombre: abrir_github
    descripcion: Abre GitHub en el navegador
    frases: ["abre github"]
    abrir_url: https://github.com
    respuesta: Listo, abrí GitHub.
```

**Probar sin micrófono:**

```bash
./venv/bin/python check_tools.py "pon bad bunny en youtube" "abre univalle"
./venv/bin/python check_tools.py --run "abre univalle"   # ejecuta la herramienta de verdad
```

### TV Samsung

`tools/mis_tools/control_tv.py` entiende «prende/apaga la tele», «abre Netflix en la tele», «sube el volumen de la tele 5» y «pon el volumen de la tele en 20». Se probó en una Samsung Tizen de 2021 (UN60AU8000).

1. Pon `tv_ip` y `tv_mac` en `config.local.json`. Están en el menú de red de la TV; conviene fijarle la IP en el router.
2. Para prenderla, activa en la TV «Encender con móvil» (Ajustes → General → Red → Configuración de experto).
3. La primera vez, la TV pregunta si deja entrar a «BMO». El permiso queda en `tv_token.txt`, que git ignora porque es una credencial.

---

## Opcional: el wake word con tu voz

El modelo original se activa con «hey BMO» en inglés y falla con otros acentos. Con unos minutos de grabaciones tuyas, BMO entrena una «cabeza» pequeña encima de openWakeWord:

```bash
./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "bmo" --n 100   # «bmo», 100 veces
./venv/bin/python benchmarks/grabar_wakeword.py parecidas                 # palabras parecidas
./venv/bin/python benchmarks/grabar_wakeword.py ambiente --segundos 180   # tu casa sin decir nada
./venv/bin/python benchmarks/entrenar_wakeword.py                         # → models/wakeword_cabeza.npz
```

Si existe `models/wakeword_cabeza.npz`, BMO la usa sola. Los detalles y los resultados están en [`benchmarks/results/wakeword_cabeza_personal.md`](benchmarks/results/wakeword_cabeza_personal.md). Las grabaciones quedan en `benchmarks/wakeword/`, que git ignora.

## Opcional: una voz propia

`voz_bmo/` tiene lo necesario para entrenar una voz de Piper: separar la voz del fondo, elegir las frases de un personaje con una huella de voz, transcribirlas, revisarlas a mano, y entrenar en Kaggle (gratis, ~10 h de GPU) desde la terminal con `voz_bmo/kaggle.sh`. Todo está en [`voz_bmo/README.md`](voz_bmo/README.md).

> ⚠️ Usa audio sobre el que tengas derechos, y no publiques el modelo ni los clips de una voz que no es tuya. El repo no incluye datos de voz.

---

## Desarrollo

```bash
./venv/bin/python -m pytest tests -q    # pruebas, sin micrófono, GUI ni Ollama
python3 cara/ventana.py --demo          # la cara sola
```

Mediciones (resultados en `benchmarks/results/`):

```bash
./venv/bin/python benchmarks/benchmark_tools.py        # ¿el LLM elige bien las herramientas?
./venv/bin/python benchmarks/benchmark_llm_ttft.py --etiqueta cpu   # tiempo hasta el primer token
./venv/bin/python benchmarks/benchmark_whisper.py      # STT en CPU frente a Vulkan
./venv/bin/python benchmarks/analizar_logs.py logs/*.log   # latencias reales de tu uso
```

`benchmark_turn.py` y `benchmark_stt_corpus.py` usan un corpus con **tu** voz. Las frases están en `benchmarks/corpus/frases.txt`; para grabarlas: `./venv/bin/python benchmarks/grabar_corpus.py`. Los audios quedan fuera de git.

### Arquitectura

```
agent.py            orquestador: wake word → grabar → transcribir → manejadores de turno → voz
core/               config, estados, reglas de turnos, corte del texto para la voz
audio/              bus del micrófono, wake word, fin de turno, STT, TTS, barge-in
llm/                cliente de Ollama, prompts, del stream a la voz
tools/              registro de herramientas, @tool, atajos, mis_tools/
cara/  gui/         las dos vistas: la cara (WebKitGTK) y la ventana tkinter
voz_bmo/            entrenar una voz de Piper
benchmarks/ tests/  mediciones y pruebas
```

Los módulos de `audio/`, `llm/`, `core/` y `tools/` no importan `agent.py`: reciben lo que necesitan como parámetro. Para el detalle (protocolo de resultados de las herramientas, cómo se elige el atajo más específico, etc.), lee [`CLAUDE.md`](CLAUDE.md).

### Lo que falta

- `check_whatsapp` y `send_whatsapp` no hacen nada todavía, y el servidor para usar el teléfono como micrófono no está implementado.
- La TV solo se probó en un modelo de Samsung.

---

## Créditos

Fork de [**be-more-agent**](https://github.com/brenpoly/be-more-agent) de [**brenpoly**](https://github.com/brenpoly): la idea, el pipeline base, las caras, los sonidos y el concepto de un agente local inspirado en BMO son suyos. Esta versión reorganiza el código y agrega el fin de turno, el STT en vivo, las herramientas, la cara pixel art y el entrenamiento de voz y de wake word.

Usa [openWakeWord](https://github.com/dscripka/openWakeWord), [Silero VAD](https://github.com/snakers4/silero-vad), [Smart Turn](https://github.com/pipecat-ai/smart-turn), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [Ollama](https://ollama.com), [Piper](https://github.com/OHF-Voice/piper1-gpl) y [IBM Granite](https://huggingface.co/ibm-granite).

*Proyecto de fans, sin fines comerciales.* «BMO» y Hora de Aventura son marcas de Cartoon Network / Warner Bros. Discovery. Este proyecto no está afiliado a ellos.

## Licencia

MIT, ver [LICENSE](LICENSE).
