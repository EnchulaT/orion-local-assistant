# BMO: a local voice assistant for Linux 🎮

**English** · [Español](README.md)

Say "BMO", talk to it in Spanish, and it answers out loud. It can also turn on the TV, search the web, set timers and open apps. Everything runs **on your computer**: your microphone audio never leaves your home (except for web searches you ask for).

```
"BMO" → wake word → recording with smart end-of-turn → transcription while you speak
      → local LLM with tools (Ollama) → neural voice (Piper), sentence by sentence
```

Measured from real usage logs on a laptop with an i5-12500H, 16 GB of RAM and integrated graphics (Iris Xe, via Vulkan), counting from when you stop talking: the text is ready in ~0.6 s, a command ("set a timer…") answers in ~1 s, and a question that goes through the LLM starts speaking in 3–5 s (median). No dedicated GPU needed.

> **Language:** BMO speaks and understands **Spanish**. Prompts, shortcut phrases and the default voice are in Spanish, and so are the code comments and docs. Switching languages means changing the STT language, the Piper voice, the prompts in `llm/prompts.py` and the tool phrases.

> This is a personal fork of [brenpoly/be-more-agent](https://github.com/brenpoly/be-more-agent) (built for the Raspberry Pi), adapted to desktop Linux x86_64. See [Credits](#credits).

---

## What's inside

| Part | Built with | Notes |
|---|---|---|
| Wake word | openWakeWord + a small "head" trained on your voice | Without a head it uses the original model (`wakeword.onnx`) |
| End of turn | Silero VAD + Smart Turn v3 | Tells a pause apart from the end of what you're saying |
| Ears (STT) | Nemotron 3.5 streaming (sherpa-onnx) | Transcribes **while** you speak; whisper.cpp is the fallback |
| Brain | Ollama, `granite4.1:3b` by default | With tool calling; common phrases go through shortcuts and skip the LLM |
| Voice | Piper (`es_MX-claude-high`) | Or a voice you train yourself (see [Your own voice](#optional-your-own-voice)) |
| Face | Pixel-art window (GTK + WebKit) | Can be swapped for a classic tkinter window |
| Eyes | Webcam + `moondream` | "BMO, what am I holding?" |

**Built-in tools:** time, calculator, battery, timers, web search (DuckDuckGo) and deep research, YouTube, camera, shut down/reboot/suspend the computer (with spoken confirmation), and control of a Samsung TV over the local network. Adding your own takes one Python file or a few lines of YAML ([how](#adding-tools)).

---

## Installation

### Requirements

- Linux x86_64. Tested on **Arch Linux** (Omarchy/Hyprland). The installer also has package lists for Debian/Ubuntu and Fedora, but those are untested.
- 16 GB of RAM recommended (8 GB is tight), ~8 GB of free disk space.
- A microphone. Headphones, or speakers with [echo cancellation](#echo-cancellation), work best.
- Optional: a GPU with Vulkan (an integrated Intel/AMD one is fine). Without Vulkan BMO still works, and the LLM is a bit slower.

### Step by step

```bash
git clone https://github.com/EnchulaT/be-more-agent-personal.git bmo
cd bmo
./instalar.sh
```

You can re-run `instalar.sh` at any time; it skips whatever is already done. It does the following:

1. **System packages.** It shows you the command and asks before using `sudo`. The packages are Python with tkinter, a compiler and cmake, ffmpeg, PortAudio, Vulkan + `glslc`, and GTK3 + WebKit2GTK 4.1 + PyGObject.
2. **Python environment** in `venv/`, from `requirements.txt`.
3. **whisper.cpp.** It clones the latest release and builds it with Vulkan if your machine supports it (`--cpu` to skip Vulkan).
4. **Models** (`scripts/descargar_modelos.sh`, ~2.9 GB): Silero VAD, Smart Turn, Nemotron, whisper large-v3-turbo and the Piper voice.
5. **Ollama.** It pulls `granite4.1:3b`, and optionally `moondream` for the camera. If Ollama is missing, it tells you how to install it: `sudo pacman -S ollama-vulkan` on Arch, or <https://ollama.com/download> elsewhere.
6. A "BMO" entry in your application menu. Finally, it runs the tests (`pytest`).

To install the system packages yourself, use `./instalar.sh --sin-sistema`.

### Running it

```bash
./start_agent.sh
```

This starts Ollama if it isn't running, using Vulkan (`BMO_OLLAMA_VULKAN=0 ./start_agent.sh` runs it on the CPU instead). It then opens BMO's face in the bottom-left corner and writes a log for each run to `logs/`. The first start takes a bit longer while the models load.

Say **"BMO"**, wait for the sound, then speak. Some examples (in Spanish):

- «¿qué hora es?» (what time is it?) · «pon un timer de cinco minutos» (set a five-minute timer)
- «busca quién ganó el partido de anoche» (search who won last night's game) · «pon lofi en youtube» (play lofi on YouTube)
- «¿qué estoy sosteniendo?» (what am I holding?, needs the camera and `moondream`)
- «apaga el computador» (shut down the computer; it asks for a "sí" first)

---

## Configuration

There are two files:

- **`config.json`** holds the project settings. It is version-controlled, so **don't put anything personal in it**.
- **`config.local.json`** holds what is specific to *your* machine. It is applied on top of `config.json`, and git ignores it. The installer creates it empty.

Every key, with its default value and a comment, is in `DEFAULT_CONFIG` in [`core/config.py`](core/config.py). These are the ones you'll most likely change:

```json
{
  "input_device": "microphone name or index",
  "text_model": "granite4.1:3b",
  "voice_model": "piper/es_MX-claude-high.onnx",
  "interfaz": "cara",
  "wake_word_threshold": 0.8,
  "tv_ip": "192.168.1.50",
  "tv_mac": "aa:bb:cc:dd:ee:ff"
}
```

- **Microphone:** `input_device: null` uses the system default. To list your devices, run `./venv/bin/python -m sounddevice`.
- **Interface:** `"cara"` (the face, default) or `"tk"` for the classic window. If the face can't start, BMO falls back to the tkinter window on its own.
- **Another language model:** any Ollama model that supports tools. 3–4B models answer quickly on a CPU; a bigger model reasons better but is slower.
- **STT:** `"stt_engine"` can be `"nemotron"` (default), `"parakeet"` (needs `bash scripts/descargar_modelos.sh --parakeet`) or `"whisper"`.

### The face and keyboard shortcuts (Hyprland)

The face runs as a separate process (`cara/ventana.py`) with the **system Python**, which has `gi`; the venv doesn't. To make it float in the bottom-left corner without stealing focus, and to get keyboard shortcuts, include [`cara/hyprland.conf`](cara/hyprland.conf) from your `~/.config/hypr/hyprland.conf`. If you cloned the repo somewhere else, **change the repo path** inside that file:

```
source = ~/path/to/bmo/cara/hyprland.conf
```

| Shortcut | What it does |
|---|---|
| `SUPER+ALT+B` | Talk without saying "BMO" |
| `SUPER+ALT+I` | Interrupt BMO |
| `SUPER+ALT+H` | Hide or show the face |

On other desktops the face still works, as a regular window. For shortcuts, bind a key in your desktop to `python3 /path/to/bmo/cara/control.py ptt` (or `interrumpir` to interrupt, or `esconder` to hide). To see the face alone, without the agent, run `python3 cara/ventana.py --demo`.

### Echo cancellation

If BMO talks through speakers, the microphone hears it. PipeWire ships an echo canceller, which you enable like this:

```bash
mkdir -p ~/.config/pipewire/pipewire.conf.d
cp config/pipewire/bmo-echo-cancel.conf ~/.config/pipewire/pipewire.conf.d/
systemctl --user restart pipewire pipewire-pulse
pactl list short sources | grep bmo_ec_source   # should show up
```

Then set `"aec_enabled": true` in `config.local.json`. If the `bmo_ec_source` source doesn't exist, BMO says so in the log and runs without echo cancellation. The canceller only removes BMO's own audio. The TV and people talking in the house are not cancelled.

### Lessons learned the hard way

- **BMO only listens after the wake word.** There are options to keep listening after it answers (`follow_up_seconds`) and to interrupt it with your voice (`barge_in`), but both are off by default. In a house with a TV, the voice detector hears "speech" several times a minute, and BMO ends up answering the TV.
- **The right wake word threshold depends on your voice and your microphone.** If BMO wakes up on its own, raise `wake_word_threshold`. If it doesn't hear you, lower it, or [train the head on your voice](#optional-a-wake-word-tuned-to-your-voice).

---

## Adding tools

**With Python:** any file in `tools/mis_tools/` loads automatically at startup.

```python
# tools/mis_tools/github.py
import webbrowser
from tools import tool

@tool(
    descripcion="Opens GitHub in the browser",
    frases=["abre github", "abrir github"],
)
def abrir_github():
    webbrowser.open("https://github.com")
    return "Listo, abrí GitHub."
```

Whatever the function returns is what BMO says. The `frases` (phrases) are shortcuts: if what you said matches one, the tool runs directly without going through the LLM. That is faster, and small models are bad at picking tools. If nothing matches, the LLM can still call the tool based on its description. A phrase with `{slots}` (e.g. `"pon {consulta} en spotify"`) passes `consulta` in as an argument. There is a template in [`tools/mis_tools/ejemplos.py`](tools/mis_tools/ejemplos.py).

**Without Python:** add an entry to `tools.yaml` to open a URL or run a command. Commands run without a shell, so nothing you say is ever interpreted as a command. This needs `pip install pyyaml`.

```yaml
tools:
  - nombre: abrir_github
    descripcion: Opens GitHub in the browser
    frases: ["abre github"]
    abrir_url: https://github.com
    respuesta: Listo, abrí GitHub.
```

**Testing without a microphone:**

```bash
./venv/bin/python check_tools.py "pon bad bunny en youtube" "abre github"
./venv/bin/python check_tools.py --run "abre github"   # actually runs the tool
```

### Samsung TV

`tools/mis_tools/control_tv.py` understands turning the TV on and off, opening Netflix, YouTube or Jellyfin, and raising, lowering or setting the volume. It was tested on a 2021 Samsung Tizen TV (UN60AU8000).

1. Put `tv_ip` and `tv_mac` in `config.local.json`. You'll find both in the TV's network menu. It's a good idea to give the TV a fixed IP in your router.
2. To turn the TV on, enable "Power On with Mobile" on the TV (Settings → General → Network → Expert Settings).
3. The first time, the TV asks whether to allow "BMO". The permission is saved in `tv_token.txt`, which git ignores because it is a credential.

---

## Optional: a wake word tuned to your voice

The original model reacts to "hey BMO" in English and struggles with other accents. With a few minutes of your own recordings, BMO trains a small "head" on top of openWakeWord:

```bash
./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "bmo" --n 100   # say "bmo" 100 times
./venv/bin/python benchmarks/grabar_wakeword.py parecidas                         # similar-sounding words
./venv/bin/python benchmarks/grabar_wakeword.py ambiente --segundos 180           # your home, saying nothing
./venv/bin/python benchmarks/entrenar_wakeword.py                                 # → models/wakeword_cabeza.npz
```

If `models/wakeword_cabeza.npz` exists, BMO uses it automatically. The details and results are in [`benchmarks/results/wakeword_cabeza_personal.md`](benchmarks/results/wakeword_cabeza_personal.md). The recordings go to `benchmarks/wakeword/`, which git ignores.

## Optional: your own voice

`voz_bmo/` has everything needed to train a Piper voice:

- separate the voice from the background;
- pick out one character's lines with a voice fingerprint;
- transcribe them, then review them by hand;
- train on Kaggle (free, ~10 h of GPU), driven from the terminal with `voz_bmo/kaggle.sh`.

The steps are in [`voz_bmo/README.md`](voz_bmo/README.md), in Spanish.

> ⚠️ Use audio you have the rights to. Don't publish the model or the clips of a voice that isn't yours. This repo contains no voice data.

---

## Development

```bash
./venv/bin/python -m pytest tests -q    # tests, no microphone, GUI or Ollama needed
python3 cara/ventana.py --demo          # just the face
```

Measurements (results go to `benchmarks/results/`):

```bash
./venv/bin/python benchmarks/benchmark_tools.py                    # does the LLM pick the right tools?
./venv/bin/python benchmarks/benchmark_llm_ttft.py --etiqueta cpu  # time to first token
./venv/bin/python benchmarks/benchmark_whisper.py                  # STT on CPU vs Vulkan
./venv/bin/python benchmarks/analizar_logs.py logs/*.log           # real latencies from your usage
```

`benchmark_turn.py` and `benchmark_stt_corpus.py` use a corpus recorded in **your** voice. The phrases are in `benchmarks/corpus/frases.txt`; to record them, run `./venv/bin/python benchmarks/grabar_corpus.py`. The audio stays out of git.

### Architecture

```
agent.py            orchestrator: wake word → record → transcribe → turn handlers → voice
core/               config, states, turn rules, splitting text for the voice
audio/              microphone bus, wake word, end of turn, STT, TTS, barge-in
llm/                Ollama client, prompts, stream to voice
tools/              tool registry, @tool, shortcuts, mis_tools/
cara/  gui/         the two views: the face (WebKitGTK) and the tkinter window
voz_bmo/            training a Piper voice
benchmarks/ tests/  measurements and tests
```

The modules in `audio/`, `llm/`, `core/` and `tools/` don't import `agent.py`. They receive what they need as parameters. For the details, such as the tool result protocol and how the most specific shortcut is chosen, read [`CLAUDE.md`](CLAUDE.md) (in Spanish).

### Known gaps

- `check_whatsapp` and `send_whatsapp` don't do anything yet, and the server for using a phone as the microphone isn't implemented.
- The TV control has only been tested on one Samsung model.

---

## Credits

Fork of [**be-more-agent**](https://github.com/brenpoly/be-more-agent) by [**brenpoly**](https://github.com/brenpoly). The idea, the base pipeline, the faces, the sounds and the concept of a local agent inspired by BMO are theirs. This version reorganizes the code and adds the end-of-turn detection, the live STT, the tool system, the pixel-art face, and voice and wake word training.

Built with [openWakeWord](https://github.com/dscripka/openWakeWord), [Silero VAD](https://github.com/snakers4/silero-vad), [Smart Turn](https://github.com/pipecat-ai/smart-turn), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [Ollama](https://ollama.com), [Piper](https://github.com/OHF-Voice/piper1-gpl) and [IBM Granite](https://huggingface.co/ibm-granite).

*A non-commercial fan project.* "BMO" and Adventure Time are trademarks of Cartoon Network / Warner Bros. Discovery. This project is not affiliated with them.

## License

MIT, see [LICENSE](LICENSE).
