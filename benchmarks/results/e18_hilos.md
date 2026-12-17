# E18 — hilos de llama.cpp en CPU

Modelo `LFM3-1.7B-Q4_K_M.gguf`, contexto 4096, 3 medidas por punto (mediana; la primera corrida se descarta), 2026-12-17 08:15.

## Equipo libre

| hilos | primer token (s) | tok/s | RAM GB | arranque s |
|---|---|---|---|---|
| 2 | 0.832 | 10.5 | 0.18 | 1.0 |
| 4 | 0.697 | 19.0 | 0.18 | 1.1 |
| 6 | 0.578 | 15.9 | 0.18 | 1.1 |
| 8 | 0.431 | 21.3 | 0.18 | 1.0 |
| 12 | 0.383 | 22.2 | 0.18 | 1.0 |
| 16 | 0.386 | 20.4 | 0.18 | 0.9 |

## Con 6 procesos quemando CPU

| hilos | primer token (s) | tok/s | RAM GB | arranque s |
|---|---|---|---|---|
| 2 | 0.56 | 14.5 | 0.18 | 1.0 |
| 4 | 0.511 | 17.7 | 0.18 | 1.1 |
| 6 | 0.453 | 20.5 | 0.18 | 1.1 |
| 8 | 0.409 | 21.2 | 0.18 | 1.0 |
| 12 | 0.399 | 18.9 | 0.18 | 1.1 |
| 16 | 0.809 | 17.3 | 0.18 | 1.0 |
