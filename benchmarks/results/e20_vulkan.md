# E20 — llama.cpp Vulkan (Iris Xe), descarga parcial y completa

Modelo `LFM3-1.7B-Q4_K_M.gguf`, 8 hilos de CPU, contexto 4096, 4 medidas (mediana), 2026-12-17 08:23. Dispositivo Vulkan0 = Intel Iris Xe (ADL GT2) con 17,8 GiB visibles (memoria compartida con la RAM); la fila `-ngl 0` es CPU pura. La columna «prompt/generación» sale de `llama-bench`.

| -ngl | prompt (t/s, llama-bench) | generación (t/s, llama-bench) | primer token en el servidor (s) | tok/s en el servidor | RAM proceso GB |
|---|---|---|---|---|---|
| 0 | 291.91 | 27.46 | 0.409 | 25.3 | 0.18 |
| 12 | 303.4 | 17.6 | 0.342 | 16.6 | 0.16 |
| 99 | 410.08 | 15.98 | 0.267 | 15.9 | 0.14 |
