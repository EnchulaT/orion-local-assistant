## What does this change? / ¿Qué cambia?

<!-- Short description and the issue it closes, e.g. "Closes #12". -->

## How was it tested? / ¿Cómo se probó?

- [ ] `./venv/bin/python -m pytest tests -q` passes
- [ ] `python check_tools.py "..."` (if `tools/` changed)
- [ ] Tried with the real agent, `./start_agent.sh` (if audio or interface changed)
- [ ] Before/after numbers from `benchmarks/` (if latency, memory or accuracy changed)

## Checklist

- [ ] No personal data in the diff (`config.local.json`, logs, `*.db`, recordings, tokens)
- [ ] New config keys are in `DEFAULT_CONFIG` (`core/config.py`)
- [ ] Still fits the budget: 8 GB of RAM, no dedicated GPU
