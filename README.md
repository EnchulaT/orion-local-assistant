# Orión: a local Spanish voice assistant for modest hardware

**English** · [Español](README.es.md)

Orión is a voice and automation assistant that runs **entirely on your computer**. You wake it with your voice, speak Spanish, and it answers out loud. Your microphone never leaves your machine. It is built for ordinary laptops: **no dedicated GPU and under 8 GB of free RAM**.

Besides conversation, it controls your computer and home: it opens apps, sets reminders that understand "tomorrow at 3" or "when I'm back", searches the web, controls a Samsung TV, remembers what you tell it, and runs background jobs ("check the disk and let me know").

```mermaid
flowchart LR
    MIC[Microphone] --> BUS[AudioBus<br/>16 kHz, single stream]
    BUS --> WW[Wake word<br/>openWakeWord + personal head]
    BUS --> FT[End of turn<br/>Silero VAD + Smart Turn]
    BUS --> STT[Nemotron STT<br/>transcribes while you speak]
    STT --> AT{Shortcut?}
    AT -- yes --> TOOLS[Tools<br/>reminders, apps, TV, search…]
    AT -- no --> ROUTER[LLM router<br/>llama.cpp]
    ROUTER -- tool --> TOOLS
    ROUTER -- chat --> CHAT[Chat LLM<br/>Tiny Aya 3B]
    ROUTER -- job --> WORKER[Job queue<br/>Qwen3.5 4B, read-only]
    MEM[(Long-term memory<br/>SQLite + FTS5)] <--> CHAT
    TOOLS --> TTS[Piper TTS<br/>sentence by sentence]
    CHAT --> TTS
    WORKER --> NOTICE[Chime + notice] --> TTS
```

## Measured numbers

Measured on an i5-12500H with 16 GB of RAM and integrated graphics. Reports live in [`benchmarks/results/`](benchmarks/results/).

| What | Result | Report |
|---|---|---|
| Speech recognition WER (150 validation recordings, Colombian Spanish) | **6.40 %** | `docs/orion/PROGRESO.md` (C06, greedy search) |
| Command ("open Spotify"): end of speech → first audio, warm median | **0.9 s** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Chat: end of speech → first spoken sentence, warm median | **2.5 s** | same |
| Whole-system memory (Python + 3 models), peak | **2.9 GiB** | same |
| Response-time cost of long-term memory | **+23 ms** | [`memoria.md`](benchmarks/results/memoria.md) |
| Automated tests (no microphone, GPU or network) | **1681** | `tests/` |

## What's inside

| Part | Built with |
|---|---|
| Wake word | [openWakeWord](https://github.com/dscripka/openWakeWord) with a head trained on your voice; several wake words, each with its own threshold |
| End of turn | [Silero VAD](https://github.com/snakers4/silero-vad) + [Smart Turn v3](https://github.com/pipecat-ai/smart-turn): tells a pause from the end of a sentence |
| Speech-to-text | Streaming Nemotron on [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), transcribing **while** you talk; Parakeet as an alternative |
| Router and tools | Deterministic shortcuts first (1–3B models pick tools poorly), then a small router on [llama.cpp](https://github.com/ggml-org/llama.cpp) |
| Chat | Tiny Aya Global 3B on its own `llama-server`, with relevant long-term memories attached |
| Background jobs | A worker with Qwen3.5 4B and read-only tools (disk, RAM, processes, network, files) that notifies you when done |
| Voice (TTS) | [Piper](https://github.com/OHF-Voice/piper1-gpl): synthesizes the next sentence while speaking the current one |
| Interface | A transparent animated "snake" in a screen corner (GTK + WebKit + layer-shell), a web dashboard, and an HTTPS portal for your phone on the local network |

**Built-in tools:** natural-language reminders that speak only when you are at the computer, long-term memory, web search over several free sources (DuckDuckGo, Google News, Wikipedia), weather, opening any installed app, YouTube and Spotify, Samsung TV control over the LAN, timers, calculator, several commands in one sentence, and shutdown/suspend with spoken confirmation.

**Privacy and safety:** all processing is local (only the web searches you ask for go out). Each tool has a permission level, dangerous actions require spoken confirmation, bubblewrap sandboxing for commands is being integrated, and logs, memory and recordings never leave your disk (they are in `.gitignore`).

## Installation

Requirements: Linux x86_64 (tested on Arch Linux with Hyprland and PipeWire), 8 GB of RAM, ~8 GB of disk and a microphone. Integrated graphics with Vulkan helps but is not required.

```bash
git clone https://github.com/EnchulaT/orion-local-assistant.git
cd orion-local-assistant
./instalar.sh          # packages, venv and models; safe to re-run
./start_agent.sh       # starts Orión and writes a log per run to logs/
```

Machine-specific settings (microphone, TV IP, city) go in `config.local.json`, which git ignores. Every key and its default is in [`core/config.py`](core/config.py).

The code, comments and docs are in Spanish, the assistant's language.

## Adding tools

Any file in `tools/mis_tools/` is loaded at startup:

```python
from tools.decorator import tool

@tool(descripcion="Abre la página de mi universidad",
      frases=["abre la u", "abre la página de la universidad"])
def abrir_universidad():
    import webbrowser
    webbrowser.open("https://www.ejemplo.edu.co")
    return "Listo, abrí la página."
```

`frases` become shortcuts that skip the LLM; the LLM schema is built from the function signature. Simple actions can also be declared in `tools.yaml`.

## Development

```bash
./venv/bin/python -m pytest tests -q          # tests, no microphone or GPU
python check_tools.py "pon lofi en youtube"   # which tool catches a phrase
python benchmarks/benchmark_turn.py           # end-of-turn on the corpus
python benchmarks/benchmark_stt_corpus.py     # STT WER
```

Work status is tracked in [`docs/orion/TAREAS.md`](docs/orion/TAREAS.md), with evidence for each change in [`docs/orion/PROGRESO.md`](docs/orion/PROGRESO.md).

## Roadmap

- **Stabilization (R01–R13, done):** tool isolation, permissions, reminders with confirmed delivery, background jobs, memory, integrated acceptance tests.
- **In progress:** echo cancellation with music and video (R14), voice corpus and personal vocabulary (R15–R16), model selection (R19).
- **Next:** a **Windows** port (WASAPI audio instead of PipeWire, no Hyprland) and packaging, so anyone with a modest laptop can run a private Spanish voice assistant.

## Credits

Orión started as a fork of [be-more-agent](https://github.com/brenpoly/be-more-agent) by [brenpoly](https://github.com/brenpoly), a voice agent for the Raspberry Pi. It has since been almost completely rewritten (audio pipeline, STT, router, tools, memory, jobs, interface and tests) and no longer uses anything from the original character.

Built on [openWakeWord](https://github.com/dscripka/openWakeWord), [Silero VAD](https://github.com/snakers4/silero-vad), [Smart Turn](https://github.com/pipecat-ai/smart-turn), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Piper](https://github.com/OHF-Voice/piper1-gpl) and the Nemotron (NVIDIA), Tiny Aya (Cohere Labs), Bonsai and Qwen models.

## License

MIT, see [LICENSE](LICENSE).
