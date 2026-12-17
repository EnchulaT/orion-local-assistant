# J04 — FTS5 contra embeddings locales (2026-12-17)

`benchmarks/benchmark_recuperacion.py` con `benchmarks/corpus_recuperacion.py` (datos ficticios): 60 recuerdos (30 con respuesta + 30 distractores) y 60 consultas (30 literales que comparten palabras, 30 paráfrasis casi sin palabras en común). CPU, 8 hilos, mientras corría una descarga de red; resultados en `recuperacion.json`.

| método | literales top1 / top3 | paráfrasis top1 / top3 | ms por consulta |
|---|---|---|---|
| FTS5 (bm25, memoria larga real) | 30/30 · 30/30 | 1/30 · 1/30 | 0,3 |
| Tiny Aya Global 3B (media de estados) | 20/30 · 23/30 | 8/30 · 12/30 | 2 615 |
| Qwen3.5-2B (media de estados) | 16/30 · 22/30 | 10/30 · 14/30 | 5 079 |
| LFM3-1.7B (media de estados) | 10/30 · 12/30 | 0/30 · 2/30 | 1 140 |

Lectura: FTS5 es perfecto con palabras compartidas y no entiende paráfrasis. Los modelos de generación usados como embeddings entienden algo de paráfrasis (≤ 1/3) pero pierden en lo literal y cuestan 1–5 s por consulta. La columna de RAM máxima del script no es fiable para esta medición (el sondeo de `VmHWM` se pierde con procesos cortos) y no se usa para decidir. El candidato especializado (un modelo de embeddings multilingüe) NO se midió: no está descargado.
