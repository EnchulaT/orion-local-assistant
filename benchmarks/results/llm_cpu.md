# TTFT del LLM: cpu

Modelo: `granite4.1:3b`. 5 corridas por pregunta; prompt real del agente.

| pregunta | corrida | TTFT (ms) | prompt_eval_count | prompt_eval (ms) | tok/s |
|---|---|---|---|---|---|
| abierta | 1 | 62167 | 3274 | 60345 | 8.0 |
| abierta | mediana 2–5 | 161 | 3274 | 114 | 8.8 |
| tool | 1 | 1973 | 3260 | 511 | 9.7 |
| tool | mediana 2–5 | 1558 | 3260 | 108 | 9.8 |
