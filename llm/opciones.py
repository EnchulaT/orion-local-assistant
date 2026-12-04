"""Opciones de Ollama del agente (y de los benchmarks, que miden con las mismas).

Dos juegos a propósito: la llamada que decide tools quiere temperatura baja (0.3, la validada por
benchmark_tools; antes producción corría a 0.7), y la de charla/resumen algo más cálida.
num_predict pone techo a la generación: «respuestas cortas» es solo una instrucción del prompt y,
si el modelo divaga, la latencia quedaba a su merced. 220/260 tokens sobran para 1-3 frases.
keep_alive va aquí pero llm.client.preparar_kwargs lo saca a la petición (dentro de options no vale).
"""
import os

# El proyecto original fijaba 4 hilos (Raspberry Pi). Aquí: todos menos 4, que quedan para la GUI,
# el audio, el wake word y Piper/whisper, que pueden correr a la vez que una llamada a Ollama.
OLLAMA_NUM_THREAD = max(4, (os.cpu_count() or 4) - 4)

_BASE = {'keep_alive': '-1', 'num_thread': OLLAMA_NUM_THREAD, 'top_k': 40, 'top_p': 0.9}

OLLAMA_OPTIONS_ROUTE = {**_BASE, 'temperature': 0.3, 'num_predict': 220}
OLLAMA_OPTIONS_CHAT = {**_BASE, 'temperature': 0.7, 'num_predict': 260}
# Resumen de deep_research: el mismo modelo (no cabe un segundo en la iGPU) con más tokens, porque
# contrasta varias fuentes en 3-6 frases.
OLLAMA_OPTIONS_DEEP_RESEARCH = {**_BASE, 'temperature': 0.5, 'num_predict': 500}
# Visión (cámara / pantalla): se usa de vez en cuando, así que NO se queda cargada para siempre como
# el modelo de texto: Ollama la saca de la memoria 2 minutos después de la última pregunta (la iGPU
# usa la RAM del sistema; gemma4:e2b ocupaba ~3 GB todo el día).
OLLAMA_OPTIONS_VISION = {**OLLAMA_OPTIONS_CHAT, 'keep_alive': '2m'}
