<a id="readme-top"></a>

<!-- PROJECT SHIELDS -->
[![Tests][tests-shield]][tests-url]
[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]

<!-- PROJECT LOGO -->
<br />
<div align="center">
  <a href="https://github.com/EnchulaT/orion-local-assistant">
    <img src="images/banner.png" alt="Orión, 100% local" width="768">
  </a>

  <p align="center">
    A private, fully local Spanish voice assistant for modest laptops: no cloud, no dedicated GPU, under 8 GB of RAM.
    <br />
    <a href="#usage"><strong>See it in action »</strong></a>
    <br />
    <br />
    <a href="README.es.md">Leer en español</a>
    &middot;
    <a href="https://github.com/EnchulaT/orion-local-assistant/issues/new?labels=bug">Report Bug</a>
    &middot;
    <a href="https://github.com/EnchulaT/orion-local-assistant/issues/new?labels=enhancement">Request Feature</a>
  </p>
</div>

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#how-it-works">How It Works</a></li>
        <li><a href="#measured-performance">Measured Performance</a></li>
        <li><a href="#security--privacy-model">Security &amp; Privacy Model</a></li>
        <li><a href="#built-with">Built With</a></li>
        <li><a href="docs/DESIGN.md">Why Orión Is Built This Way</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#adding-your-own-tools">Adding Your Own Tools</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

<!-- ABOUT THE PROJECT -->
## About The Project

<!-- IMAGE: main screenshot (the assistant on the desktop: the animated snake in the corner while it answers) -->
<!-- [![Orión screenshot][product-screenshot]](#usage) -->

<p align="center"><img src="images/estados.png" alt="Orión sleeping, listening and happy" width="336"></p>

> 🎨 **Work in progress:** the look and the user experience (on-screen indicator, dashboard, sounds and voice) are still being designed and may change soon.

Orión is a voice and automation assistant that runs **entirely on your computer**. You wake it with your voice, speak Spanish, and it answers out loud. Your microphone never leaves your machine; the only thing that goes out is a web search you explicitly ask for.

Most voice assistants either send everything to the cloud or need a powerful GPU. Orión is built for the laptops most people actually own:

* **Private:** speech recognition, language models and voice synthesis all run locally.
* **Light:** the whole system peaks at 2.9 GiB of RAM and runs on integrated graphics.
* **Fast:** commands answer in about 0.9 s and conversation starts speaking in about 2.5 s.
* **Useful:** besides chatting, it sets natural-language reminders, remembers what you tell it, opens apps, searches the web, controls a Samsung TV and runs background jobs ("check the disk and let me know").

The code, comments and docs are in Spanish, the assistant's language.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### How It Works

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

* **Wake word:** openWakeWord with a small head trained on your own voice; several wake words, each with its own threshold.
* **End of turn:** Silero VAD plus Smart Turn v3 tell a thinking pause from the end of a sentence.
* **Speech-to-text:** streaming Nemotron transcribes *while* you talk, so the text is ready when you stop.
* **Routing:** deterministic shortcuts catch common commands first (1–3B models pick tools poorly); the rest goes to a small router model.
* **Chat and jobs:** a 3B chat model with long-term memory, and a 4B worker with read-only tools for background jobs.
* **Voice:** Piper synthesizes the next sentence while the current one is playing.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Measured Performance

Measured on an Intel i5-12500H laptop with 24 GB of RAM and integrated graphics. Every number has a report in [`benchmarks/results/`](benchmarks/results/).

| Metric | Result | Report |
|---|---|---|
| Speech recognition WER (150 validation recordings, Colombian Spanish) | **6.40 %** | [`stt_busqueda.json`](benchmarks/results/stt_busqueda.json) |
| Command: end of speech → first audio (warm median) | **0.9 s** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Chat: end of speech → first spoken sentence (warm median) | **2.5 s** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Whole-system memory, peak (Python + 3 models) | **2.9 GiB** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Response-time cost of long-term memory | **+23 ms** | [`memoria.md`](benchmarks/results/memoria.md) |
| Automated tests (no microphone, GPU or network) | **1681** | [`tests/`](tests/) |

> **About "8 GB":** 8 GB is the hard memory budget for the assistant. The measured peak is 2.9 GiB (on my 24 GB laptop), so on an 8 GB laptop it still leaves comfortable room for the operating system and a browser.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Security & Privacy Model

* **Nothing personal leaves your machine.** Speech recognition, language models and voice run locally. Your settings (`config.local.json`), memory and reminders (`*.db`), logs and voice recordings stay on disk and are excluded from git; only the web searches you ask for go out.
* **Background jobs are read-only.** The worker model can inspect disk, RAM, processes, network and files and read your reminders and memory, but has no tool that writes, deletes or runs arbitrary commands.
* **Dangerous actions need your voice.** Shutdown, restart and suspend ask for a spoken "yes" within a short time window, and every tool has a permission level. Sandboxing commands with bubblewrap is being integrated.

The reasoning behind these and other decisions is in [**Why Orión is built this way**](docs/DESIGN.md).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Built With

* [![Python][Python-badge]][Python-url]
* [llama.cpp](https://github.com/ggml-org/llama.cpp): router, chat and worker models
* [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx): streaming Nemotron speech recognition
* [openWakeWord](https://github.com/dscripka/openWakeWord): wake word detection
* [Silero VAD](https://github.com/snakers4/silero-vad) and [Smart Turn](https://github.com/pipecat-ai/smart-turn): end-of-turn detection
* [Piper](https://github.com/OHF-Voice/piper1-gpl): neural text-to-speech
* [![SQLite][SQLite-badge]][SQLite-url] with FTS5: reminders and long-term memory
* GTK 3 + WebKit2 + gtk-layer-shell: the on-screen interface

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- GETTING STARTED -->
## Getting Started

### Prerequisites

* Linux x86_64. Tested on Arch Linux with Hyprland and PipeWire; the installer also lists packages for Debian/Ubuntu and Fedora (untested).
* 8 GB of RAM and about 8 GB of free disk space.
* A microphone. Integrated graphics with Vulkan helps but is not required.

### Installation

1. Clone the repo
   ```sh
   git clone https://github.com/EnchulaT/orion-local-assistant.git
   cd orion-local-assistant
   ```
2. Run the installer. It installs system packages (asking before using `sudo`), creates the Python venv and downloads the models. It is safe to re-run.
   ```sh
   ./instalar.sh
   ```
3. Put your machine-specific settings (microphone, TV IP, city) in `config.local.json`, which git ignores. Every key and its default is documented in [`core/config.py`](core/config.py).
   ```json
   {
     "input_device": null,
     "tv_ip": "192.168.1.50",
     "ciudad": "Bogotá"
   }
   ```
4. Start Orión. A log of each run is written to `logs/`.
   ```sh
   ./start_agent.sh
   ```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- USAGE EXAMPLES -->
## Usage

Say the wake word, wait for the tone and speak. Some examples (Orión speaks Spanish):

| You say | What happens |
|---|---|
| «recuérdame mañana a las 3 llamar al banco» | Saves a reminder and speaks it tomorrow at 3, once you are at the computer |
| «recuerda que mi hermana no come papa» | Stores it in long-term memory and uses it in later conversations |
| «prende la tele y abre YouTube» | Runs both commands in order on the TV |
| «busca quién ganó el partido de anoche» | Searches several free sources and summarizes the answer |
| «revisa el disco y me avisas» | Starts a background job and chimes when it is done |
| «apaga el computador» | Asks for a spoken "yes" before doing it |

<!-- IMAGE: demo GIF (say the wake word, ask something, hear and see the answer) -->
<p align="center"><img src="images/demo.gif" alt="Illustrated demo: Orión wakes up, listens and answers" width="640"></p>
<p align="center"><sub>Illustration of a typical exchange, not a screen recording.</sub></p>

<!-- IMAGE: optional, the web dashboard or the phone portal -->
<!-- ![Orión dashboard][dashboard-screenshot] -->

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## Adding Your Own Tools

Any Python file in `tools/mis_tools/` is loaded at startup:

```python
from tools.decorator import tool

@tool(descripcion="Abre la página de mi universidad",
      frases=["abre la u", "abre la página de la universidad"])
def abrir_universidad():
    import webbrowser
    webbrowser.open("https://www.ejemplo.edu.co")
    return "Listo, abrí la página."
```

The `frases` become shortcuts that skip the LLM, and the LLM schema is built from the function signature. Simple actions can also be declared in `tools.yaml`. To check which tool catches a phrase without a microphone:

```sh
python check_tools.py "pon lofi en youtube"
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ROADMAP -->
## Roadmap

- [x] Real-time audio pipeline: wake word, smart end of turn, streaming speech recognition
- [x] Tool routing with deterministic shortcuts and a small router model
- [x] Natural-language reminders with presence detection and confirmed delivery
- [x] Long-term memory and background jobs
- [x] Permission levels and spoken confirmation for dangerous actions
- [ ] New visual identity and user experience (pixel art)
- [ ] Echo cancellation with background music and video
- [ ] Better recognition of proper names and personal vocabulary
- [ ] Lighter models that keep the same quality
- [ ] Windows port (WASAPI audio instead of PipeWire)
- [ ] Multi-language support (English STT/TTS and prompt localization)
- [ ] One-click packaging for Linux and Windows

See the [open issues](https://github.com/EnchulaT/orion-local-assistant/issues) for proposed features and known issues.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTRIBUTING -->
## Contributing

Contributions are what make the open source community such an amazing place to learn, inspire, and create. Any contributions you make are **greatly appreciated**.

If you have a suggestion that would make this better, please fork the repo and create a pull request. You can also simply open an issue with the tag "enhancement".

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the development setup, conventions and what never to commit.

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Run the tests (`./venv/bin/python -m pytest tests -q`)
4. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
5. Push to the Branch (`git push origin feature/AmazingFeature`)
6. Open a Pull Request

### Top contributors:

<a href="https://github.com/EnchulaT/orion-local-assistant/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=EnchulaT/orion-local-assistant" alt="contrib.rocks image" />
</a>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->
## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for more information.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->
## Contact

EnchulaT: [@EnchulaT](https://github.com/EnchulaT)

Project Link: [https://github.com/EnchulaT/orion-local-assistant](https://github.com/EnchulaT/orion-local-assistant)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ACKNOWLEDGMENTS -->
## Acknowledgments

* [be-more-agent](https://github.com/brenpoly/be-more-agent) by [brenpoly](https://github.com/brenpoly): Orión started as a fork of this Raspberry Pi voice agent and has since been almost completely rewritten
* [openWakeWord](https://github.com/dscripka/openWakeWord), [Silero VAD](https://github.com/snakers4/silero-vad), [Smart Turn](https://github.com/pipecat-ai/smart-turn), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [llama.cpp](https://github.com/ggml-org/llama.cpp) and [Piper](https://github.com/OHF-Voice/piper1-gpl)
* The Nemotron (NVIDIA), Tiny Aya (Cohere Labs), Bonsai and Qwen models
* [Best-README-Template](https://github.com/othneildrew/Best-README-Template)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[tests-shield]: https://img.shields.io/github/actions/workflow/status/EnchulaT/orion-local-assistant/tests.yml?branch=main&style=for-the-badge&label=tests
[tests-url]: https://github.com/EnchulaT/orion-local-assistant/actions/workflows/tests.yml
[contributors-shield]: https://img.shields.io/github/contributors/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[contributors-url]: https://github.com/EnchulaT/orion-local-assistant/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[forks-url]: https://github.com/EnchulaT/orion-local-assistant/network/members
[stars-shield]: https://img.shields.io/github/stars/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[stars-url]: https://github.com/EnchulaT/orion-local-assistant/stargazers
[issues-shield]: https://img.shields.io/github/issues/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[issues-url]: https://github.com/EnchulaT/orion-local-assistant/issues
[license-shield]: https://img.shields.io/github/license/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[license-url]: https://github.com/EnchulaT/orion-local-assistant/blob/main/LICENSE
[product-screenshot]: images/screenshot.png
[demo-gif]: images/demo.gif
[dashboard-screenshot]: images/dashboard.png
[Python-badge]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://www.python.org/
[SQLite-badge]: https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white
[SQLite-url]: https://www.sqlite.org/
