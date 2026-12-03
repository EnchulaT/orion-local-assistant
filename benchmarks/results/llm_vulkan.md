# TTFT del LLM: vulkan

Modelo: `granite4.1:3b`. 5 corridas por pregunta; prompt real del agente.

| pregunta | corrida | TTFT (ms) | prompt_eval_count | prompt_eval (ms) | tok/s |
|---|---|---|---|---|---|
| abierta | 1 | 31595 | 3274 | 29915 | 8.6 |
| abierta | mediana 2–5 | 164 | 3274 | 122 | 8.4 |
| tool | 1 | 2079 | 3260 | 505 | 8.8 |
| tool | mediana 2–5 | 1731 | 3260 | 118 | 8.9 |
