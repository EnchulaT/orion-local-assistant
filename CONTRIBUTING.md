# Contributing to Orión

Thanks for your interest in Orión! Issues and pull requests are welcome in **English or Spanish** (*se aceptan en inglés o en español*).

## Ways to help

* **Report a bug** with the [bug template](https://github.com/EnchulaT/orion-local-assistant/issues/new?template=bug_report.yml). Include your distro, RAM, CPU/GPU and the relevant part of the log in `logs/`. Remove anything personal first: logs contain what you said.
* **Propose a feature** with the [feature template](https://github.com/EnchulaT/orion-local-assistant/issues/new?template=feature_request.yml).
* **Pick an issue** labeled [`good first issue`](https://github.com/EnchulaT/orion-local-assistant/labels/good%20first%20issue) or [`help wanted`](https://github.com/EnchulaT/orion-local-assistant/labels/help%20wanted).
* **Add a tool**: most new abilities are one Python file in `tools/mis_tools/` (see the README).

## Development setup

```sh
git clone https://github.com/EnchulaT/orion-local-assistant.git
cd orion-local-assistant
./instalar.sh              # or ./instalar.sh --sin-sistema to skip system packages
```

## Before opening a pull request

1. **Run the tests.** They need no microphone, GPU or network; tests that need a model from `models/` skip themselves when it is missing.
   ```sh
   ./venv/bin/python -m pytest tests -q
   ```
2. **If you touched `tools/`**, check that your phrases are caught by the right tool:
   ```sh
   python check_tools.py "your phrase here"
   ```
3. **If you changed latency, memory or accuracy**, run the matching script in `benchmarks/` and include the before/after numbers in the PR.
4. **Audio or interface changes** must also be tried with the real agent (`./start_agent.sh`).

## Code conventions

* **Code, comments, commit messages and docs are written in Spanish**, the assistant's language. If you are not comfortable writing Spanish, write in English and the maintainer will help translate.
* Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) with a scope: `feat(memoria): …`, `fix(audio): …`, `docs: …`.
* Every config key must exist in `DEFAULT_CONFIG` in `core/config.py` (a test checks this).
* New tools return plain text (it is spoken as is) through the `@tool` decorator; do not modify `agent.py` to add a tool.
* The resource budget matters: Orión must keep running on a laptop with 8 GB of RAM and no dedicated GPU. Changes that add a model or a resident process need measurements.

## Never commit personal data

`.gitignore` already excludes these, but double-check your diff:

* `config.local.json` (your IPs, devices, city), `tv_token.txt` and any credential
* `logs/`, `*.db` (reminders, memory) and `memory.json`
* voice recordings (`benchmarks/corpus/*.wav`, `benchmarks/wakeword/`, `benchmarks/turnos/`)

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
