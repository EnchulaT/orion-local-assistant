# E06 · Turno completo: latencia, CPU y memoria

2026-12-16 12:14 · 16 hilos · carga al terminar 9.9 (1 min), 7.1 (5 min)

Tiempos en ms. Con n < 20 el p95 coincide con el máximo.

## Frío

| Medida | n | p50 | p95 | máx |
|---|---|---|---|---|
| Carga de motores | 5 | 11345 | 11834 | 11834 |
| STT | 5 | 515 | 770 | 770 |
| Atajo o router | 5 | 1 | 485 | 485 |
| Orden: fin del audio → primer audio | 5 | 538 | 1280 | 1280 |
| Charla: primera frase | 5 | 1401 | 1906 | 1906 |
| TTS: primer pedazo | 5 | 35 | 39 | 39 |
| Charla: fin del audio → primer audio | 5 | 2107 | 2716 | 2716 |
| CPU por turno, con la respuesta entera (s·núcleo) | 5 | 52.21 | 85.10 | 85.10 |

## Caliente

| Medida | n | p50 | p95 | máx |
|---|---|---|---|---|
| STT | 30 | 715 | 1125 | 1196 |
| Atajo o router | 30 | 1 | 468 | 536 |
| Orden: fin del audio → primer audio | 30 | 909 | 1496 | 1615 |
| Charla: primera frase | 30 | 1789 | 2629 | 2818 |
| TTS: primer pedazo | 30 | 32 | 47 | 53 |
| Charla: fin del audio → primer audio | 30 | 2503 | 3404 | 3851 |
| CPU por turno, con la respuesta entera (s·núcleo) | 30 | 67.38 | 117.09 | 147.33 |

Rutas de las órdenes: {'atajo': 19, 'router: tool': 4, 'router: sin tool': 12}

## Memoria del conjunto (RSS máximo, MiB)

Máximo simultáneo: **2945 MiB**

| Proceso | máx |
|---|---|
| Orión · Python | 1715 |
| tiny-aya-global-q4_k_m | 736 |
| Ternary-Bonsai-2-2B-Q2_0 | 343 |
| router-bmo-q8_0 | 194 |
| modprobe | 5 |
| nvidia-modprobe | 2 |

No incluye la ventana de la interfaz. El RSS cuenta páginas compartidas en cada proceso.
