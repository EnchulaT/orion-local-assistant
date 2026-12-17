# E19 — afinidad entre núcleos de rendimiento y eficiencia

Modelo `LFM3-1.7B-Q4_K_M.gguf`, contexto 4096, 4 medidas (mediana), 2026-12-17 08:17. La afinidad se aplica solo al proceso del servidor y termina con él: el sistema queda como estaba.

## Equipo libre

| afinidad | primer token (s) | tok/s | RAM GB | arranque s |
|---|---|---|---|---|
| predeterminada (todos) | 0.416 | 22.9 | 0.18 | 0.9 |
| solo rendimiento | 0.646 | 19.5 | 0.18 | 0.9 |
| solo eficiencia | 0.411 | 22.1 | 0.18 | 1.0 |

## Con 4 procesos quemando CPU

| afinidad | primer token (s) | tok/s | RAM GB | arranque s |
|---|---|---|---|---|
| predeterminada (todos) | 0.648 | 16.0 | 0.18 | 1.0 |
| solo rendimiento | 0.521 | 21.4 | 0.18 | 1.1 |
| solo eficiencia | 0.422 | 21.3 | 0.18 | 1.1 |
