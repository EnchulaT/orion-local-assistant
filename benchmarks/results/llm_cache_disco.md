# Arranque en frío del LLM: caché del prompt en disco (llama-server)

Modelo `granite4.1:3b` (GGUF de Ollama), ngl 0, ctx 8192, prompt real (compacto, 38 tools).

| arranque | cargar servidor | calentar | 1.er turno (TTFT) | tokens procesados en el turno | tool | total hasta el 1.er token |
|---|---|---|---|---|---|---|
| frío (sin caché) | 2.5 s | 30.20 s | 2.16 s | 10 | get_time | **34.9 s** |
| caché restaurada | 1.4 s | 0.06 s | 1.93 s | 10 | get_time | **3.4 s** |

- Tras un resumen de búsqueda: turno siguiente TTFT 3.23 s, 14 tokens procesados, tool `set_timer`.
- RAM de llama-server (VmRSS): 754 MB. Archivo de caché: 292 MB.

## Antes: Ollama (Vulkan, como lo arranca `start_agent.sh`), mismo prompt de hoy (2026-12-11)

`benchmark_llm_ttft.py`, corrida 1 = Ollama recién arrancado: **23,3 s** hasta el primer token
(prefill de 2992 tokens en 21,6 s; Ollama corta el contexto a 4096). Corridas 2–5: 138 ms abierta,
1,6 s con tool; 9,2–9,5 tok/s.

## Experimento previo (scratchpad, misma máquina): Vulkan frente a CPU en llama-server

| | prefill en frío (3570 tok) | restaurar | 1.er turno tras restaurar | generación |
|---|---|---|---|---|
| Vulkan (`-ngl 99`) | 26,4 s | 0,07 s | 1,38 s | 8,3–8,7 tok/s |
| CPU (`-ngl 0`) | 28,9 s | 0,07 s | 1,23 s | 9,7–11,0 tok/s |

Por eso `llamacpp_ngl` es 0: con la caché, el frío deja de importar y la CPU genera más rápido.

## Conclusión

Con `"llm_backend": "llamacpp"` el primer turno tras arrancar BMO pasa de ~23–35 s a **3,4 s**
(1,4 s cargar el servidor + 0,06 s restaurar + ~2 s del turno). El archivo (~290 MB, en `cache_llm/`)
se rehace solo cuando cambia el prompt (tools, memoria larga, modelo); se guardan los 2 últimos.
Falta: probarlo con voz (`./start_agent.sh`) y decidir si se deja encendido.
