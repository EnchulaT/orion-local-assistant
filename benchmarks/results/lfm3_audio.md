# LFM3-Audio-2B (voz a voz) en el i5-12500H

Medido el 2026-12-03 con llama.cpp `c1d3746` (compilado con Vulkan, `llama.cpp/` fuera de git) y el
GGUF oficial `LiquidAI/LFM3-Audio-2B-GGUF` (backbone Q8_0 o Q4_K_M + `mmproj-…-Q8_0`, en
`models/lfm3-audio/`). Muestras para escuchar en `models/voces_prueba/lfm3/`.

## Velocidad de la voz (`llama-tts`, frase de 4,8–5,3 s, `--tts-lang es`)

«audio/proceso» > 1 significa que genera más rápido que tiempo real (no se entrecorta).

| backbone | dispositivo | hilos | audio/proceso |
|---|---|---|---|
| Q8_0 | Vulkan (Iris Xe) | 4 | 0,51–0,67 |
| Q8_0 | Vulkan | 8 | 0,55 |
| Q8_0 | CPU | 4 | 0,58–0,60 |
| Q8_0 | CPU | 6 | 0,69 |
| Q8_0 | CPU | 8 | 0,75 |
| Q8_0 | CPU | 12 | 0,69 |
| Q8_0 | CPU | 16 | 0,59 |
| Q4_K_M | CPU | 8 | 0,72 |
| **Q4_K_M** | **CPU** | **12** | **0,90** |

Ninguna configuración llega a tiempo real; Vulkan es más lento que la CPU. Piper genera muy por
encima de tiempo real (primer audio en ~0,16–0,30 s).

## Voz a voz por `/v1/realtime` (Q8_0, CPU, 8 hilos)

`benchmarks/exploratorio/lfm3_realtime.py`: una sesión, 6 frases del corpus mandadas al ritmo real.
Tiempos desde el fin del audio del usuario.

| prompt | tools | 1.er audio (turnos 2–6) | 1.er turno | idioma | tools |
|---|---|---|---|---|---|
| corto (1 línea, español) | 0 | 0,70–2,0 s | 0,8 s | español | — (repite los comandos: «¿Qué hora es?») |
| BMO real (4243 car., inglés) | 23 | 0,85–0,97 s | 15,6 s (prefill del prompt) | **inglés** | 3/3 comandos bien; preguntas: «I'll search…» sin buscar ni contestar |
| BMO + «responde en español» | 23 | 0,85–0,99 s | 12,5 s | **inglés** | 3/3 comandos; 1 búsqueda |
| corto + tools | 23 | 0,77–0,87 s | 8,0 s | mezcla | desordenados (enciende la tele al preguntar qué cocinar, va un turno atrasado) |

- **Lo bueno:** el primer audio llega a ~0,8 s tras dejar de hablar (BMO hoy: ~8 s por turno). El
  audio se procesa mientras llega, así que no hay espera de STT.
- **Lo malo:**
  1. Genera la voz a ~0,45× tiempo real en esta sesión (5,2 s de audio en ~11,6 s): sin un búfer
     grande, la respuesta se entrecorta. Con búfer, el primer audio se iría a varios segundos.
  2. Con el prompt de BMO responde en inglés; con un prompt en español, los tools fallan.
  3. Sabe menos que granite («No tengo información sobre el color del cielo»).
- El prefill del prompt (8–15 s) es una vez por sesión: se puede precalentar al arrancar.

## Conclusión

En este hardware LFM3-Audio no puede ser el camino principal todavía: la voz no sale en tiempo
real y el español con tools no es estable. Vale volver a probarlo si llama.cpp acelera el decodificador
de audio, o con un prompt de BMO escrito en español y pocos tools. Lo que sí se puede aprovechar ya es
la idea: procesar el audio mientras se habla, que es lo que hace Nemotron en el STT
(`stt_corpus.md`).
