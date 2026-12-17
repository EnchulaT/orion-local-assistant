# R07 — encargo ya iniciado cuando entra voz

2026-12-17 12:47. Turnos de voz (STT→charla→TTS) durante 30 s; el encargo lleva 6 s corriendo cuando entra la voz (3 pasos de modelo). Pérdida = turno fallido o más de 2× el p95 de la voz sola.

| escenario | turnos | p50 (s) | p95 (s) | pérdidas | pasos del encargo | encargo terminó (s) | pausas | liberados | RAM pico (GB) | RAM al acabar la voz (GB) |
|---|---|---|---|---|---|---|---|---|---|---|
| voz sola | 7 | 3.38 | 4.009 | 0 | 0 | None | - | - | 1.95 | - |
| sin ceder | 5 | 6.11 | 8.699 | 1 | 3 | 51.7 | 0 | 0 | 1.99 | 1.94 |
| cediendo | 7 | 3.329 | 3.565 | 0 | 3 | 73.3 | 2 | 2 | 2.04 | 1.62 |
