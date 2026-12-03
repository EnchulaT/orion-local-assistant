# Resumen de search_web: CPU frente a Vulkan (2026-12-03)

En vivo, en los turnos con `search_web`, del inicio del resumen al primer audio pasaban 6–7,5 s
(logs del 2026-12-03). Causa: el resumen procesa desde cero los resultados (~480 tokens; no hay
caché posible porque cambian en cada búsqueda) y el prefill en CPU va a 55–80 tok/s. La llamada de
resumen **no** borra la caché del prompt principal (el turno siguiente sigue en ~0,6 s de prefill).

granite4.1:3b Q4_K_M, mismo system prompt de resumen que `agent.py`, tres búsquedas reales distintas,
`num_predict` 120. «1er fragmento» = primer texto que `dividir_para_tts` entrega al TTS (6 palabras).

| Servidor | tokens | prefill | 1er token | 1er fragmento | generación |
|---|---|---|---|---|---|
| CPU | 486 | 6,00 s | 6,06 s | 7,14 s | 15,3 tok/s |
| CPU | 475 | 7,43 s | 7,45 s | 9,48 s | 14,6 tok/s |
| CPU | 490 | 8,03 s | 8,05 s | 8,91 s | 15,0 tok/s |
| Vulkan (Iris Xe) | 486 | 2,08 s | 2,13 s | 3,67 s | 10,7 tok/s |
| Vulkan (Iris Xe) | 475 | 2,40 s | 2,43 s | 5,87 s | 10,3 tok/s |
| Vulkan (Iris Xe) | 490 | 2,39 s | 2,42 s | 3,62 s | 10,9 tok/s |

Vulkan: `OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1 ollama serve`. Decisión del usuario: usar Vulkan
(`start_agent.sh` lo arranca así si Ollama no corre). Pendiente: confirmar con voz y `[LAT]`.
