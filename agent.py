# =========================================================================
#  Be More Agent 🤖
#  A Local, Offline-First AI Agent for Raspberry Pi
#
#  Copyright (c) 2026 brenpoly
#  Licensed under the MIT License
#  Source: https://github.com/brenpoly/be-more-agent
#
#  DISCLAIMER:
#  This software is provided "as is", without warranty of any kind.
#  This project is a generic framework and includes no copyrighted assets.
# =========================================================================

import faulthandler
faulthandler.enable()  # si el proceso muere por una señal (segfault), deja la traza de cada hilo en el log
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import threading
import time
import json
import os
import subprocess
import random
import re
import unicodedata
import sys
import select
import traceback
import atexit
import contextlib
import datetime
import warnings
import wave
import struct 
import webbrowser
import urllib.parse
import io

# Suppress harmless library warnings
warnings.filterwarnings("ignore", category=RuntimeWarning, module="ddgs")

# Core dependencies
import sounddevice as sd
import numpy as np
import scipy.signal 
try:
    # Solo se usa para hablar con whisper-server (STT persistente, ver
    # WHISPER_SERVER_BIN más abajo). Si no está instalado, el agente cae de
    # vuelta a whisper-cli por turno automáticamente -- no es dependencia
    # dura.
    import requests
except ImportError:
    requests = None
try:
    # Extracción de texto limpio de páginas completas para deep_research
    # (ver _run_deep_research más abajo). Si no está instalado, deep_research
    # sigue funcionando pero solo con snippets cortos de DDG, igual que
    # search_web -- no es dependencia dura.
    import trafilatura
except ImportError:
    trafilatura = None
import cv2  # Captura de cámara genérica (V4L2) — reemplaza rpicam-still,
            # que es exclusivo de Raspberry Pi OS / libcamera.

try:
    # Puente HTTP para hablarle a BMO desde el celular y para el webhook
    # de WhatsApp (ver _start_phone_server más abajo). Si no está
    # instalado, el agente arranca igual -- el puente simplemente no se
    # levanta, no es dependencia dura del resto del pipeline.
    from flask import Flask, request, jsonify, Response
except ImportError:
    Flask = None

# --- AI ENGINES ---
import openwakeword
from openwakeword.model import Model
import ollama 

# --- WEB SEARCH (Using your working import) ---
from ddgs import DDGS 
import tools
from tools.web_search import extract_deep_research_query, extract_youtube_query
from audio.fast_stt import FastWhisperSTT
import audio.fast_wakeword as wakeword
from audio.fast_wakeword import WakeWordFeeder
from audio.wakeword_head import DetectorCabeza
from audio.bus import AudioBus
from audio.endpointing import EnergyEndpointer, cargar_endpointer_vad, FRAME_MS
from audio.vad import SileroVAD
from audio.barge_in import BargeInWatcher
from core.turnos import (BargeInDecider, BuzonAvisos, elegir_disparador, elegir_frase_puente, preroll_para,
                         pico, respaldo_permitido, respuesta_confirmacion, texto_para_memoria)
from audio.frases_cache import FRASES_PUENTE
from core.text_split import dividir_para_tts
import math
import audio.fast_recorder as recorder
import audio.fast_tts as fast_tts
import audio.tts_piper as tts_piper

# =========================================================================
# 1. CONFIGURATION & CONSTANTS
# =========================================================================

CONFIG_FILE = "config.json"
MEMORY_FILE = "memory.json"
BMO_IMAGE_FILE = "current_image.jpg"
WAKE_WORD_MODEL = "./wakeword.onnx"     # modelo original (inglés, «hey bmo»): respaldo
WAKE_WORD_THRESHOLD = 0.5

# HARDWARE SETTINGS
INPUT_DEVICE_NAME = None

DEFAULT_CONFIG = {
    "text_model": "gemma3:1b",
    "vision_model": "moondream",
    "voice_model": "piper/en_GB-semaine-medium.onnx",
    # Hablante dentro de un modelo multi-hablante de Piper (int). None = el único hablante,
    # o el por defecto del modelo. Ej.: es_ES-sharvard-medium tiene 1 = F (femenina).
    "voice_speaker": None,
    # Idioma de los fonemas de Piper (ej. "es-419"). None = el del .onnx.json de la voz. Sirve para
    # que una voz entrenada en inglés (la de BMO original, piper/bmo.onnx) lea español.
    "voice_espeak": None,
    # El primer fragmento de una respuesta puede cortarse en una coma si ya tiene estas palabras,
    # para que BMO empiece a hablar antes. 0 = solo oraciones completas.
    "tts_first_chunk_words": 6,
    # Si el LLM no empezó a hablar en estos ms (y no pidió un tool), BMO dice una frase corta
    # de espera ("A ver…"). Solo en la llamada que decide tools. 0 = desactivado.
    # Apagado por defecto: el LLM casi siempre tarda más de 600 ms, así que sonaba en cada
    # turno y se mezclaba con los sonidos de «pensando» (al usuario le resultó fastidioso).
    "bridge_after_ms": 0,
    # Motor de STT: "whisper", "parakeet" o "nemotron" (sherpa-onnx, CPU). Con los dos últimos,
    # whisper-server sigue arrancando como respaldo y para los turnos de confirmación (usan prompt).
    # Nemotron es streaming: transcribe mientras se graba (ver benchmarks/results/stt_corpus.md).
    "stt_engine": "whisper",
    "parakeet_dir": "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
    "nemotron_dir": "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11",
    "nemotron_idioma": "es",
    # Sonidos de «pensando» mientras el LLM trabaja (sounds/thinking_sounds). Con respuestas
    # rápidas apenas aportan y al usuario le resultan molestos.
    "thinking_sounds": True,
    # Nemotron empieza a oír este tiempo antes de la voz que confirma Silero (que la confirma tarde).
    # Medido con el endpointer real: 640 ms da WER 0,158 (whisper 0,151 en los mismos turnos);
    # 256 ms, 0,236; 1 s, 0,224.
    "nemotron_margen_ms": 640,
    # Si Nemotron deja el turno vacío, se reintenta con whisper solo si el pico del audio llega a
    # este nivel (0 = siempre). Con audio casi en silencio whisper solo inventa texto, en 3–24 s.
    "stt_respaldo_pico_min": 0.05,
    # Cancelación de eco con PipeWire (config/pipewire/bmo-echo-cancel.conf, ver README): el
    # micrófono lee de bmo_ec_source y el audio de BMO sale por bmo_ec_sink. Para barge-in
    # con parlantes. No cancela el audio de la TV.
    "aec_enabled": False,
    # Dispositivo de salida de sounddevice (None = el por defecto; "pulse" con aec_enabled).
    "output_device": None,
    "chat_memory": True,
    "chat_memory_turns": 2,
    "no_speech_timeout": 4.5,
    # Pi-era default assumed a dedicated small LCD run in kiosk mode. On a
    # normal desktop (with a WM you also use for everything else) forcing
    # fullscreen just leaves a huge empty/grey area around the 800x480
    # face, since the canvas itself is never resized to match. Default is
    # a normal, fixed-size window; set to true if you ever drive this from
    # a dedicated small screen again.
    "fullscreen": False,
    "camera_rotation": 0,
    "system_prompt_extras": "",
    "input_device": None,
    "input_sample_rate": None,
    # Speech-to-text (whisper.cpp). "stt_model" must be a MULTILINGUAL ggml
    # model (no ".en" in the filename) for "stt_language" to have any
    # effect — an ".en" model is English-only regardless of -l. Default
    # here is Spanish since that's the daily-use language; set to "auto"
    # to let whisper detect the language per-utterance (slightly slower,
    # useful if you regularly mix English/Spanish in the same session).
    "stt_model": "./whisper.cpp/models/ggml-base.bin",
    "stt_language": "es",
    # Biases whisper's decoder toward this vocabulary (proper nouns,
    # acronyms, common commands) without slowing anything down — this is
    # whisper.cpp's native "--prompt" flag, not an LLM call. Tune it to
    # whatever names/words you say most and whisper keeps mangling.
    "stt_initial_prompt": "BMO, Cali, Valle del Cauca, Universidad del Valle, Raspberry Pi, iPod, WhatsApp.",
    # How many silent RMS chunks (see silence_duration/chunk math below) at
    # the very start of a recording are spent measuring the room's ambient
    # noise floor, instead of comparing straight against "silence_threshold".
    # A fan, traffic, or a noisier mic can sit above a fixed 0.006 RMS at
    # rest — when that happens "silence" never triggers and recording runs
    # all the way to max_record_time, which is the most likely reason BMO
    # feels like it waits too long after you stop talking. 0.25s matches
    # the old fixed warmup, just used on purpose now instead of discarded.
    "noise_calibration_seconds": 0.25,
    # --- DEEP RESEARCH ---
    # Interruptor maestro: ponlo en false para volver EXACTAMENTE al
    # comportamiento anterior (solo search_web, 3 fuentes cortas, sin
    # detección de "investiga.../opiniones sobre..."). No hace falta tocar
    # código ni reinstalar nada para revertir.
    "deep_research_enabled": True,
    # Cuántos resultados pedir a DDG (search_web pide 3 fijos).
    "deep_research_search_results": 8,
    # De esos resultados, a cuántos les baja la página completa (vía
    # trafilatura) en vez de quedarse con el snippet corto de DDG. Más alto
    # = mejor cobertura pero más lento (cada fetch es una request HTTP real).
    "deep_research_max_sources": 4,
    # Timeout por página individual. Si una tarda más que esto se descarta
    # (se usa su snippet corto como respaldo) en vez de colgar el turno.
    "deep_research_fetch_timeout": 5,
    # --- SISTEMA DE TOOLS GENERICO ---
    # Interruptor maestro: con true, los atajos por frase se leen del registro
    # de tools (cada tool trae las suyas) y se cargan automaticamente
    # tools/mis_tools/*.py y tools.yaml. Ponlo en false para volver EXACTAMENTE
    # al comportamiento anterior (atajos fijos de deep_research/open_youtube,
    # sin cargar tools de usuario). No hace falta tocar codigo para revertir.
    "generic_tools_enabled": True,
    # --- WAKE WORD PERSONAL ---
    # Cabeza entrenada con tu voz (benchmarks/entrenar_wakeword.py) sobre los
    # embeddings de openWakeWord: acepta «bmo», «hey bmo» y «oye bmo». Si el
    # archivo no existe (o "") se usa el wakeword.onnx original con umbral 0.5.
    "wake_word_head": "./models/wakeword_cabeza.npz",
    # null = los que se guardaron al entrenar (umbral 0.9, 3 fragmentos de 80 ms).
    "wake_word_threshold": None,
    "wake_word_frames": None,
    # Ignora el wake word si el pico de los últimos 2 s no llega a este nivel (0 = apagado).
    # La cabeza reconoce «bmo» sin importar el volumen y disparaba con voces lejanas (TV, otra
    # habitación): el turno siguiente era ruido y whisper inventaba texto. Positivos de
    # entrenamiento: pico ≥ 0,071; activaciones lejanas del log 2026-12-03: 0,008–0,07.
    "wake_word_pico_min": 0.05,
    # Un solo flujo de micrófono (audio/bus.py) para wake word, grabación y PTT.
    # false = camino anterior, en el que cada etapa abre su propio stream.
    "audio_bus": True,
    # Fin de turno: "vad" = Silero VAD + Smart Turn (audio/endpointing.py, solo con audio_bus);
    # cualquier otro valor = energía (EnergyEndpointer). Si falta un modelo, cae a energía.
    "endpointing": "vad",
    "vad_model": "models/silero_vad.onnx",
    "turn_model": "models/smart-turn-v3.onnx",
    # Umbral de voz de Silero: probabilidad por encima de la cual un frame cuenta como voz.
    "vad_threshold": 0.5,
    # Silencio mínimo tras la voz para consultar a Smart Turn (ms).
    "vad_min_silence_ms": 250,
    # Umbral de Smart Turn: probabilidad de turno completo para cerrar la grabación.
    "turn_threshold": 0.5,
    # Silencio máximo tras la voz: cierra aunque Smart Turn diga que el turno sigue abierto (ms).
    "turn_max_silence_ms": 1200,
    # Interrupción mientras BMO habla: "off", "solo_wakeword" (decir «bmo» corta),
    # "audifonos" (además, voz sostenida) o "parlantes" (voz sostenida, más exigente).
    # "off" por defecto: con parlantes y sin cancelación de eco (aec_enabled), el vigilante oía a
    # BMO mismo y lo interrumpía solo (log real del 2026-12-02). La barra espaciadora sigue sirviendo.
    "barge_in": "off",
    # Tiempos del ducking: bajar el volumen, confirmar la voz y restaurarlo si no era nada (ms).
    "barge_in_duck_ms": 150,
    "barge_in_restore_ms": 800,
    # Voz sostenida para confirmar el corte (ms). None = automático: 350 ms, o 500 ms en "parlantes".
    "barge_in_confirm_ms": None,
    # Tras una respuesta, escuchar sin wake word durante estos segundos (0 = desactivado).
    # Desactivado por defecto: en esta casa Silero oye «voz» (TV, gente) 4–10 veces por minuto
    # en el ambiente, así que sin wake word BMO se pone a responderle a la TV en bucle.
    "follow_up_seconds": 0,
    # Prompt compacto: system, few-shots y descripciones de tools más cortos (menos tokens, el LLM
    # genera más rápido). Apagado: hay que medir que no baje la fidelidad (benchmark_tools.py).
    "prompt_compacto": False,
    # Memoria de largo plazo («recuerda que…», «qué sabes de mí», «olvida que…»), en memoria_larga.json.
    # Apagada: con false los tools ni se registran. Los datos entran al prompt al arrancar BMO.
    "memoria_larga": False,
    # Guarda los ~2 s de audio de cada activación en esta carpeta (ignorada
    # por git). Las falsas se mueven a benchmarks/wakeword/falsas/ y se
    # reentrena: así aprende de sus errores. "" = no guardar.
    "wake_word_save_activations": "./benchmarks/wakeword/activaciones",
    # --- PHONE BRIDGE ---
    # Servidor HTTP para (a) hablarle a BMO desde el celular y (b) el
    # puente de WhatsApp (webhook de notificaciones + tool send_whatsapp).
    # Requiere Flask (pip install flask --break-system-packages). Para
    # hablar desde el celular ADEMÁS hace falta HTTPS real -- los
    # navegadores bloquean el micrófono fuera de HTTPS/localhost -- vía
    # `tailscale cert <tu-hostname>.<tailnet>.ts.net`; sin eso el webhook
    # de WhatsApp funciona igual, pero el mic remoto no.
    "phone_server_enabled": True,
    "phone_server_port": 8420,
    "phone_tls_cert": "",
    "phone_tls_key": "",
    # Puerto donde escucha el bridge de Termux EN EL CELULAR (ver
    # phone/termux_bridge.py) -- lo usa send_whatsapp para pedirle al
    # teléfono que abra un chat con el mensaje precargado.
    "phone_bridge_port": 8421,
    # IP de Tailscale de TU celular (correr `tailscale status` en la
    # laptop y buscar el nombre del teléfono). Vacío = send_whatsapp
    # devuelve un error explicando qué falta en vez de fallar oscuro.
    "phone_tailscale_ip": "",
    # Nombre en minúscula -> número con código de país sin '+' ni espacios
    # (ej. "573001234567"). Permite decir "mandale a mama" en vez de
    # dictar el número completo cada vez.
    "whatsapp_contacts": {}
}

# --- HARDWARE-ADAPTIVE THREAD COUNTS ---
# The upstream project hardcoded num_thread=4 and "-t 4" everywhere, tuned
# for a 4-core Raspberry Pi with nothing else running. On a 12-core/16-thread
# machine that leaves most of the CPU idle during inference, so derive both
# from os.cpu_count() instead. OLLAMA_NUM_THREAD leaves a few threads free
# for the GUI thread, the audio callback, openWakeWord inference, and the
# Piper/whisper subprocesses that can run concurrently with an Ollama call.
_CPU_COUNT = os.cpu_count() or 4
OLLAMA_NUM_THREAD = max(4, _CPU_COUNT - 4)
WHISPER_NUM_THREAD = max(4, min(8, _CPU_COUNT))

# --- WHISPER SERVER (STT persistente) ---
# transcribe_audio() lanzaba whisper-cli como subprocess NUEVO en cada turno,
# lo que recarga el modelo ggml completo desde disco cada vez. Con
# ggml-base.bin (~140MB) ese costo ya se sentía; con ggml-large-v3-turbo.bin
# (~1.5GB, el modelo activo en config.json desde el cambio de ago-2026) es
# casi seguro el mayor cuello de botella de todo el pipeline -- se paga el
# reload completo en CADA turno, no solo una vez.
#
# whisper.cpp trae un servidor HTTP (examples/server) que carga el modelo
# una sola vez y responde por /inference sin recargar -- mismo principio que
# ya usa Ollama vía keep_alive=-1 más abajo. warm_up_logic() lo levanta al
# arrancar (dentro del estado "Calentando el cerebro", antes de la primera
# frase) y transcribe_audio() le pega por HTTP en vez de spawnear whisper-cli.
#
# Requiere compilar un target extra que whisper-cli ya no incluye por
# defecto en todos los setups de CMake:
#     cmake --build whisper.cpp/build --config Release -j --target whisper-server
# Si el binario no existe (o `requests` no está instalado), el agente NO se
# rompe: se degrada en silencio a whisper-cli por turno, igual que antes de
# este cambio.
WHISPER_SERVER_BIN = "./whisper.cpp/build/bin/whisper-server"
WHISPER_SERVER_PUBLIC_DIR = "./whisper.cpp/examples/server/public"
WHISPER_SERVER_HOST = "127.0.0.1"
WHISPER_SERVER_PORT = 8178
# large-v3-turbo por Vulkan en la Iris Xe puede tardar bastante en el primer
# load (compilación de shaders incluida) -- generoso a propósito porque solo
# se paga una vez, al arrancar, nunca por turno.
WHISPER_SERVER_STARTUP_TIMEOUT = 45.0

# LLM SETTINGS
# Two option sets on purpose: the tool-decision call ("should I call a tool,
# and with what arguments?") wants low temperature — this is exactly what
# the benchmark validated (0.3) and what production was NOT using before
# (it was running at 0.7, i.e. more randomness than what got tested). The
# chat/summary options stay warmer for natural-sounding spoken replies.
# num_predict: ninguna llamada tenía techo de generación. El system prompt
# pide "respuestas cortas", pero eso es una instrucción de texto -- si el
# modelo no la sigue (o divaga en una pregunta abierta), no había ningún
# límite real y la latencia de esa respuesta quedaba a merced del modelo.
# 220/260 tokens son generosos para "1-3 frases habladas" pero acotan el
# peor caso sin recortar respuestas normales.
OLLAMA_OPTIONS_ROUTE = {
    'keep_alive': '-1',
    'num_thread': OLLAMA_NUM_THREAD,
    'temperature': 0.3,
    'top_k': 40,
    'top_p': 0.9,
    'num_predict': 220
}

OLLAMA_OPTIONS_CHAT = {
    'keep_alive': '-1',
    'num_thread': OLLAMA_NUM_THREAD,
    'temperature': 0.7,
    'top_k': 40,
    'top_p': 0.9,
    'num_predict': 260
}

# Kept as an alias for any code path that still refers to the old name
# (e.g. vision calls, which don't use tools and aren't part of the
# tool-decision benchmark).
OLLAMA_OPTIONS = OLLAMA_OPTIONS_CHAT

# Pase de síntesis de deep_research: mismo TEXT_MODEL que todo lo demás
# (ver decisión de no cargar un segundo modelo -- RAM compartida en la
# iGPU), pero con más tokens de salida porque se espera contrastar varias
# fuentes en vez de una respuesta de 1-3 frases como search_web normal.
OLLAMA_OPTIONS_DEEP_RESEARCH = {
    'keep_alive': '-1',
    'num_thread': OLLAMA_NUM_THREAD,
    'temperature': 0.5,
    'top_k': 40,
    'top_p': 0.9,
    'num_predict': 500
}

def load_config():
    config = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                user_config = json.load(f)
                config.update(user_config)
        except Exception as e:
            # This used to print one line that scrolled off screen under
            # the rest of the startup log — easy to miss the fact that
            # your real config.json (including text_model) was silently
            # ignored in favor of DEFAULT_CONFIG. Made it impossible to miss.
            print("=" * 70, flush=True)
            print(f"[CONFIG ERROR] Could not parse {CONFIG_FILE}: {e}", flush=True)
            print(f"[CONFIG ERROR] Falling back to DEFAULT_CONFIG — this "
                  f"means text_model='{DEFAULT_CONFIG['text_model']}', NOT "
                  f"whatever you set in {CONFIG_FILE}. Fix the JSON syntax "
                  f"(common culprits: stray characters, missing/extra "
                  f"commas) and restart.", flush=True)
            print("=" * 70, flush=True)
    return config

CURRENT_CONFIG = load_config()

# Cancelación de eco: hay que fijar el origen y el destino de PulseAudio ANTES de abrir
# cualquier stream (el plugin «pulse» de ALSA los lee al abrir).
if CURRENT_CONFIG.get("aec_enabled"):
    os.environ["PULSE_SOURCE"] = "bmo_ec_source"
    os.environ["PULSE_SINK"] = "bmo_ec_sink"
    if not CURRENT_CONFIG.get("input_device"):
        CURRENT_CONFIG["input_device"] = "pulse"
    if not CURRENT_CONFIG.get("output_device"):
        CURRENT_CONFIG["output_device"] = "pulse"
TEXT_MODEL = CURRENT_CONFIG["text_model"]
VISION_MODEL = CURRENT_CONFIG["vision_model"]

def check_tool_support_at_startup(model_name):
    """Best-effort early warning if TEXT_MODEL doesn't support native
    tool-calling, instead of only finding out after the first spoken
    request fails. Uses `ollama show`'s "capabilities" field (present on
    recent Ollama versions); silently skips the check if that field isn't
    available or the server isn't reachable yet — the runtime fallback in
    chat_and_respond() still catches it either way."""
    try:
        info = ollama.show(model_name)
        capabilities = info.get("capabilities") if isinstance(info, dict) else getattr(info, "capabilities", None)
        if capabilities is not None and "tools" not in capabilities:
            print("=" * 70, flush=True)
            print(f"[STARTUP WARNING] text_model '{model_name}' does not report "
                  f"'tools' in its capabilities — it likely does NOT support "
                  f"native tool-calling. time/search/battery/system tools will "
                  f"silently fall back to plain chat. Consider switching "
                  f"text_model to a model with confirmed tool support (e.g. "
                  f"qwen2.5:1.5b).", flush=True)
            print("=" * 70, flush=True)
    except Exception:
        # Older ollama client/server without "capabilities", model not
        # pulled yet, server not up yet, etc. — not fatal, just skip.
        pass

check_tool_support_at_startup(TEXT_MODEL)


from core import memoria_larga
from core.alucinaciones import es_alucinacion, es_alucinacion_de_respaldo
from llm.modelos import aviso_modelo_ausente, es_modelo_ausente, modelo_instalado


def check_vision_model_at_startup(model_name):
    """Avisa al arrancar si el modelo de visión no está instalado (si Ollama no responde, calla)."""
    try:
        instalados = [m.model for m in ollama.list().models]
    except Exception:
        return
    if not modelo_instalado(model_name, instalados):
        print(f"[VISION] El modelo de visión '{model_name}' no está instalado: la cámara no "
              f"funcionará. Instálalo con: ollama pull {model_name}", flush=True)


check_vision_model_at_startup(VISION_MODEL)

from audio.device_utils import resolve_input_device, choose_input_samplerate

INPUT_DEVICE_NAME = resolve_input_device(CURRENT_CONFIG)
if INPUT_DEVICE_NAME is not None:
    try:
        device_info = sd.query_devices(INPUT_DEVICE_NAME)
        print(f"[AUDIO] Using input device: {device_info.get('name', INPUT_DEVICE_NAME)}", flush=True)
    except Exception:
        print(f"[AUDIO] Using input device index: {INPUT_DEVICE_NAME}", flush=True)

from core.state import BotStates


# --- NATIVE TOOL SCHEMA (Ollama /api/chat "tools" parameter) ---
# Tools del usuario (tools/mis_tools/*.py + tools.yaml): se descubren solos.
# Con "generic_tools_enabled": false no se cargan (comportamiento anterior).
if CURRENT_CONFIG.get("generic_tools_enabled", True):
    tools.load_user_tools(CURRENT_CONFIG)
TOOLS = tools.get_tools()
# Variante compacta del prompt (menos tokens). La variable de entorno permite medirla sin tocar config.json.
PROMPT_COMPACTO = bool(CURRENT_CONFIG.get("prompt_compacto")) or os.environ.get("BMO_PROMPT_COMPACTO") == "1"

# --- SYSTEM PROMPT --- (ver llm/prompts.py)
from llm.llamadas_texto import llamada_en_texto
from llm.prompts import (BASE_SYSTEM_PROMPT, BASE_SYSTEM_PROMPT_COMPACTO, TOOL_FEW_SHOT,
                         TOOL_FEW_SHOT_COMPACTO, compactar_tools)
if PROMPT_COMPACTO:
    BASE_SYSTEM_PROMPT = BASE_SYSTEM_PROMPT_COMPACTO
    TOOL_FEW_SHOT = TOOL_FEW_SHOT_COMPACTO
    TOOLS = compactar_tools(TOOLS)
from llm.client import ollama_chat_safe, preparar_kwargs
from llm.memory import load_chat_history, save_chat_history, contexto_reciente


def build_system_prompt(tools_list, extras=""):
    """Actualiza la lista real de herramientas activas y agrega reglas de calidad para voz."""
    tool_names = [
        t.get("function", {}).get("name")
        for t in (tools_list or [])
        if t.get("function", {}).get("name")
    ]
    prompt = BASE_SYSTEM_PROMPT
    if tool_names:
        replacement = (
            "- Your only real tools are: "
            + ", ".join(tool_names)
            + ".\n  If asked what tools/abilities you have, list these in plain spoken text.\n"
            "  Never say you have no tools, and never invent tools you don't have."
        )
        prompt = re.sub(
            r"- Your only real tools are:.*?Never say you have no tools, and never invent tools you don't have\.",
            replacement,
            prompt,
            flags=re.DOTALL,
        )
    spoken_rules = (
        "\nSPOKEN QUALITY RULES:\n"
        "- Always reply in the SAME language the user used (Spanish by default when spoken in Spanish).\n"
        "- Output plain spoken text only: NO markdown (**bold**, *italics*, # headings, bullet lists), NO emojis, NO raw URLs.\n"
        "- Keep plain answers concise, natural, and direct (1-3 short sentences).\n"
        "- For search_web queries in Spanish or about local topics, write the query in Spanish."
    )
    parts = [prompt.strip(), spoken_rules.strip()]
    if extras and extras.strip():
        parts.append(extras.strip())
    return "\n\n".join(parts)


_extras = CURRENT_CONFIG.get("system_prompt_extras", "")
if CURRENT_CONFIG.get("memoria_larga"):
    _extras = f"{_extras}\n{memoria_larga.para_prompt()}"
SYSTEM_PROMPT = build_system_prompt(TOOLS, _extras)

_EXTENDED_THINKING_HINTS = ("qwen3", "granite3.1-moe", "granite4", "gemma4", "deepseek-r1", "gpt-oss")
_NO_THINK_MODELS = set()


def ollama_chat_smart(**kwargs):
    """Llama a ollama.chat() apagando 'think' en modelos razonadores con fallback seguro."""
    kwargs = preparar_kwargs(kwargs)
    model = kwargs.get("model", "")
    lower = (model or "").lower()
    if model not in _NO_THINK_MODELS and any(h in lower for h in _EXTENDED_THINKING_HINTS):
        call_kwargs = dict(kwargs)
        call_kwargs["think"] = False
        try:
            return ollama.chat(**call_kwargs)
        except TypeError:
            _NO_THINK_MODELS.add(model)
            return ollama.chat(**kwargs)
        except ollama.ResponseError as e:
            if "think" in str(e).lower():
                _NO_THINK_MODELS.add(model)
                return ollama.chat(**kwargs)
            raise
    return ollama_chat_safe(**kwargs)

from core.timing import step_timer
from core.latency import TurnLatency, marcar

# Sound Directories
greeting_sounds_dir = "sounds/greeting_sounds"
ack_sounds_dir = "sounds/ack_sounds"
thinking_sounds_dir = "sounds/thinking_sounds"
error_sounds_dir = "sounds/error_sounds"

# =========================================================================
# 2. GUI CLASS
# =========================================================================

class PuenteHablado:
    """Temporizador de la frase puente de un turno: dispara si el LLM aún no habló ni pidió tools."""

    def __init__(self, gui, segundos):
        self.gui = gui
        self._hablo = threading.Event()
        self._tools = threading.Event()
        self._timer = threading.Timer(segundos, self._disparar)
        self._timer.daemon = True

    def iniciar(self):
        self._timer.start()

    def hablo(self):
        self._hablo.set()
        self._timer.cancel()

    def hay_tools(self):
        self._tools.set()

    def cancelar(self):
        self._timer.cancel()

    def _disparar(self):
        if self._hablo.is_set() or self._tools.is_set() or self.gui.interrupted.is_set():
            return
        self.gui._decir_frase_puente()


class BotGUI:
    BG_WIDTH, BG_HEIGHT = 800, 480 
    OVERLAY_WIDTH, OVERLAY_HEIGHT = 400, 300 

    def __init__(self, master):
        self.master = master
        master.title("Pi Assistant")
        self.fullscreen_enabled = bool(CURRENT_CONFIG.get("fullscreen", False))
        if self.fullscreen_enabled:
            master.attributes('-fullscreen', True)
        else:
            # Windowed at the assets' native size instead of fullscreen —
            # see the "fullscreen" comment in DEFAULT_CONFIG. Plays nicely
            # with a tiling WM: it's just one more normal-sized window.
            master.geometry(f"{self.BG_WIDTH}x{self.BG_HEIGHT}")
            master.resizable(False, False)
        master.bind('<Escape>', self.exit_fullscreen)
        
        # Inputs
        master.bind('<Return>', self.handle_ptt_toggle)
        master.bind('<space>', self.handle_speaking_interrupt)
        atexit.register(self.safe_exit)
        
        # State
        self.current_state = BotStates.WARMUP
        self.current_volume = 0 
        self.animations = {}
        self.current_frame_index = 0
        self.current_overlay_image = None
        
        self.permanent_memory = self.load_chat_history()
        self.session_memory = []
        self.thinking_sound_active = threading.Event()
        
        self.last_ptt_time = 0 
        self.ptt_event = threading.Event()       
        self.recording_active = threading.Event() 
        self.interrupted = threading.Event() 
        self.turn_latency = None
        
        self.tts_queue = []          
        self.tts_queue_lock = threading.Lock()
        # Avisos de otros hilos (timer): si llegan en medio de un turno, se dicen al terminarlo.
        self.avisos = BuzonAvisos(self._decir_aviso) 
        self.tts_thread = None       
        self.tts_active = threading.Event()
        # Ganancia del TTS (ducking durante un posible barge-in) y lo dicho en el turno actual.
        self.tts_gain = 1.0
        self.dicho_en_turno = []
        # Vigilante de barge-in (None = desactivado) y si la última vuelta dejó respuesta.
        self.barge_watcher = None
        self._hubo_respuesta = False
        self._ultima_frase_puente = None
        self.current_audio_process = None 
        self.exiting = False

        # whisper-server persistente (ver audio.stt_whisper). None/False
        # hasta que warm_up_logic() lo levante con éxito; transcribe_audio()
        # cae a whisper-cli por turno mientras tanto.
        self.config = CURRENT_CONFIG
        self.stt = FastWhisperSTT(CURRENT_CONFIG)
        # Parakeet o Nemotron (opcional, stt_engine): se cargan en warm_up_logic, fuera del hilo de la GUI.
        self.stt_parakeet = None
        self.stt_nemotron = None
        # Transcriptor en vivo del último turno grabado (Nemotron), pendiente de transcribe_audio().
        self._oyente_stt = None
        # Bus de audio compartido (None = camino anterior). Lo crea warm_up_logic().
        self.audio_bus = None
        self.wake_feeder = None
        self.whisper_server_proc = None
        self.whisper_server_ready = False

        # Cached index of the working /dev/video* node for capture_image()
        # (see _grab_camera_frame). None means "not probed yet".
        self._camera_index = None

        # Pending confirmation for destructive system actions
        # (shutdown / reboot / suspend). Set by chat_and_respond() when the
        # LLM requests one of these, cleared on confirm/deny/timeout.
        self.pending_confirmation = None
        self.pending_confirmation_expiry = 0.0
        # 15s no alcanzaba: con el pipeline STT actual (grabación adaptativa
        # ~2-4s + transcripción vía whisper-server ~6s con
        # ggml-large-v3-turbo.bin) el turno de respuesta del usuario YA
        # consume 8-10s él solo, antes de sumar los ~7s que tarda el TTS en
        # decir la pregunta. El timer ahora arranca DESPUÉS de terminar de
        # hablar la pregunta (ver CONFIRM_ACTION más abajo), así que 18s da
        # margen real. Si cambias stt_model a uno más rápido
        # (ggml-base.bin, ya evaluado en otras sesiones) puedes bajarlo con
        # confianza.
        self.CONFIRMATION_WINDOW_SECONDS = 18

        # Whether TEXT_MODEL actually supports Ollama's native tools=
        # parameter. Starts True (optimistic); chat_and_respond flips it to
        # False the first time Ollama rejects the call with "does not
        # support tools", so a misconfigured/incompatible model degrades to
        # plain chat instead of throwing "¡Se colgó el cerebro!" on every turn.
        self.tools_supported = True

        # --- WAKE WORD INITIALIZATION ---
        print("[INIT] Loading Wake Word...", flush=True)
        self.oww_model = None
        self.wake_threshold = WAKE_WORD_THRESHOLD
        cabeza = CURRENT_CONFIG.get("wake_word_head") or ""
        if cabeza and os.path.exists(cabeza):
            try:
                self.oww_model = DetectorCabeza.cargar(cabeza, frames=CURRENT_CONFIG.get("wake_word_frames"))
                meta = self.oww_model.cabeza.meta
                umbral = CURRENT_CONFIG.get("wake_word_threshold")
                self.wake_threshold = float(umbral if umbral is not None else meta.get("umbral", 0.9))
                print(f"[INIT] Wake word personal cargado ({cabeza}, umbral {self.wake_threshold}, "
                      f"{self.oww_model.confirmador.n} fragmentos, frases: {meta.get('frases')}).", flush=True)
            except Exception as e:
                print(f"[WAKE] No se pudo cargar la cabeza personal ({e}); uso el modelo original.", flush=True)
                self.oww_model = None
        elif cabeza:
            print(f"[WAKE] No existe {cabeza}; uso el modelo original (entrénalo con "
                  "benchmarks/entrenar_wakeword.py).", flush=True)
        if self.oww_model is None and os.path.exists(WAKE_WORD_MODEL):
            try:
                self.oww_model = Model(wakeword_model_paths=[WAKE_WORD_MODEL])
                print("[INIT] Wake Word Loaded.", flush=True)
            except TypeError:
                try:
                    self.oww_model = Model(wakeword_models=[WAKE_WORD_MODEL])
                    print("[INIT] Wake Word Loaded (New API).", flush=True)
                except Exception as e:
                    print(f"[CRITICAL] Failed to load model: {e}")
            except Exception as e:
                print(f"[CRITICAL] Failed to load model: {e}")
        elif self.oww_model is None:
            print(f"[CRITICAL] Model not found: {WAKE_WORD_MODEL}")

        # GUI Setup
        self.background_label = tk.Label(master)
        self.background_label.place(x=0, y=0, width=self.BG_WIDTH, height=self.BG_HEIGHT)
        self.background_label.bind('<Button-1>', self.toggle_hud_visibility) 
        
        self.overlay_label = tk.Label(master, bg='black')
        self.overlay_label.bind('<Button-1>', self.toggle_hud_visibility)
        
        self.response_text = tk.Text(master, height=6, width=60, wrap=tk.WORD, 
                                     state=tk.DISABLED, bg="#ffffff", fg="#000000", font=('Arial', 12)) 
        
        self.status_var = tk.StringVar(value="Initializing...")
        self.status_label = ttk.Label(master, textvariable=self.status_var, background="#2e2e2e", foreground="white")
        
        self.exit_button = ttk.Button(master, text="Exit & Save", command=self.safe_exit)

        self.load_animations()
        self.update_animation() 
        
        threading.Thread(target=self.safe_main_execution, daemon=True).start()

    # --- HELPERS ---

    def safe_exit(self):
        if self.exiting:
            return
        self.exiting = True
        print("\n--- SHUTDOWN SEQUENCE ---", flush=True)

        # Deja que el hilo de audio (_listen_loop / record_voice_*) note self.exiting
        # y cierre su propio sd.InputStream desde dentro. Forzar el cierre desde este
        # hilo mientras el otro está bloqueado en stream.read() causa un segfault
        # (condición de carrera a nivel de PortAudio/C). El sd.stop() de abajo queda
        # solo como red de seguridad.
        if self.barge_watcher is not None:
            self.barge_watcher.stop()
        if self.audio_bus is not None:
            self.audio_bus.stop()
        time.sleep(0.2)

        if self.current_audio_process:
            try:
                self.current_audio_process.terminate()
                self.current_audio_process.wait(timeout=1)
            except: pass

        self._stop_whisper_server()
        fast_tts.shutdown()

        self.recording_active.clear()
        self.thinking_sound_active.clear()
        self.tts_active.clear() 
        
        self.save_chat_history()
        
        try:
            ollama.generate(model=TEXT_MODEL, prompt="", keep_alive=0)
        except: pass
        try:
            sd.stop()
        except: pass

        try:
            self.master.quit()
        except Exception:
            pass
        
    def exit_fullscreen(self, event=None):
        if self.fullscreen_enabled:
            self.master.attributes('-fullscreen', False)
        self.safe_exit()

    def toggle_hud_visibility(self, event=None):
        try:
            if self.response_text.winfo_ismapped():
                self.response_text.place_forget()
                self.status_label.place_forget()
                self.exit_button.place_forget()
            else:
                self.response_text.place(relx=0.5, rely=0.82, anchor=tk.S)
                self.status_label.place(relx=0.5, rely=1.0, anchor=tk.S, relwidth=1)
                self.exit_button.place(x=10, y=10)
        except tk.TclError: pass

    def handle_ptt_toggle(self, event=None):
        current_time = time.time()
        if current_time - self.last_ptt_time < 0.5: 
            return 
        self.last_ptt_time = current_time

        if self.recording_active.is_set():
            print("[PTT] Toggle OFF", flush=True)
            self.recording_active.clear() 
        else:
            if self.current_state == BotStates.IDLE or "Wait" in self.status_var.get():
                print("[PTT] Toggle ON", flush=True)
                self.recording_active.set() 
                self.ptt_event.set()

    def handle_speaking_interrupt(self, event=None):
        if self.current_state == BotStates.SPEAKING or self.current_state == BotStates.THINKING:
            self.interrumpir("tecla")

    def interrumpir(self, motivo):
        """Corta la respuesta en curso: vacía la cola de TTS, mata el audio y ajusta la memoria."""
        print(f"[BARGE-IN] {motivo}", flush=True)
        self.interrupted.set()
        self.thinking_sound_active.clear()
        with self.tts_queue_lock:
            self.tts_queue.clear()
        if self.current_audio_process:
            try: self.current_audio_process.terminate()
            except: pass
        self.tts_gain = 1.0
        self._ajustar_memoria_por_interrupcion()
        self.set_state(BotStates.IDLE, "Interrumpido.")

    def _esperar_tts_callado(self, timeout):
        """Espera (como mucho `timeout` s) a que el TTS en curso termine de cortarse."""
        limite = time.monotonic() + timeout
        while self.tts_active.is_set() and time.monotonic() < limite:
            time.sleep(0.02)

    def _guardar_respuesta_asistente(self, texto):
        """Guarda la respuesta en memoria; si se interrumpió, solo lo dicho (y nada si no dijo nada)."""
        contenido = texto_para_memoria(texto, self.dicho_en_turno, self.interrupted.is_set())
        if contenido:
            self.session_memory.append({"role": "assistant", "content": contenido})

    def _ajustar_memoria_por_interrupcion(self):
        """Si la última respuesta quedó a medias, guarda solo lo que se llegó a decir."""
        if self.session_memory and self.session_memory[-1].get("role") == "assistant":
            contenido = texto_para_memoria(self.session_memory[-1]["content"], self.dicho_en_turno, True)
            if contenido:
                self.session_memory[-1]["content"] = contenido
            else:
                self.session_memory.pop()  # no alcanzó a decir nada: el turno queda sin respuesta

    def load_animations(self):
        base_path = "faces"
        states = ["idle", "listening", "thinking", "speaking", "error", "capturing", "warmup"] 
        for state in states:
            folder = os.path.join(base_path, state)
            self.animations[state] = []
            if os.path.exists(folder):
                files = sorted([f for f in os.listdir(folder) if f.lower().endswith('.png')])
                for f in files:
                    img = Image.open(os.path.join(folder, f)).resize((self.BG_WIDTH, self.BG_HEIGHT))
                    self.animations[state].append(ImageTk.PhotoImage(img))
            if not self.animations[state]:
                if state in self.animations.get("idle", []):
                     self.animations[state] = self.animations["idle"]
                else:
                    # Blue screen fallback
                    blank = Image.new('RGB', (self.BG_WIDTH, self.BG_HEIGHT), color='#0000FF')
                    self.animations[state].append(ImageTk.PhotoImage(blank))

    def update_animation(self):
        frames = self.animations.get(self.current_state, []) or self.animations.get(BotStates.IDLE, [])
        if not frames:
            self.master.after(500, self.update_animation)
            return

        if self.current_state == BotStates.SPEAKING:
            if len(frames) > 1:
                self.current_frame_index = random.randint(1, len(frames) - 1)
            else:
                self.current_frame_index = 0 
        else:
            self.current_frame_index = (self.current_frame_index + 1) % len(frames)

        self.background_label.config(image=frames[self.current_frame_index])
        
        speed = 50 if self.current_state == BotStates.SPEAKING else 500
        self.master.after(speed, self.update_animation)

    def set_state(self, state, msg="", cam_path=None):
        def _update():
            if msg: print(f"[STATE] {state.upper()}: {msg}", flush=True)
            if self.current_state != state:
                self.current_state = state
                self.current_frame_index = 0
            if msg: self.status_var.set(msg)
            if cam_path and os.path.exists(cam_path) and state in [BotStates.THINKING, BotStates.SPEAKING]:
                try:
                    img = Image.open(cam_path).resize((self.OVERLAY_WIDTH, self.OVERLAY_HEIGHT))
                    self.current_overlay_image = ImageTk.PhotoImage(img)
                    self.overlay_label.config(image=self.current_overlay_image)
                    self.overlay_label.place(x=200, y=90)
                except: pass
            else:
                self.overlay_label.place_forget()
        self.master.after(0, _update)

    def append_to_text(self, text, newline=True):
        def _update():
            self.response_text.config(state=tk.NORMAL)
            if newline: 
                self.response_text.insert(tk.END, text + "\n")
            else: 
                self.response_text.insert(tk.END, text)
            
            self.response_text.see(tk.END)
            self.response_text.config(state=tk.DISABLED)
            
        self.master.after(0, _update)

    def _stream_to_text(self, chunk):
        def update_text_stream():
            self.response_text.config(state=tk.NORMAL)
            self.response_text.insert(tk.END, chunk)
            self.response_text.see(tk.END) 
            self.response_text.config(state=tk.DISABLED)
        self.master.after(0, update_text_stream)

    # =========================================================================
    # 3. ACTION ROUTER
    # =========================================================================
    
    def execute_action_and_get_result(self, tool_name, args=None):
        """Dispatches a tool call coming from Ollama's native tool_calls."""
        return tools.execute_tool(tool_name, args=args, context=self)

    def _execute_system_action(self, action_name):
        """Runs a previously-confirmed destructive system action."""
        return tools.system_tools.execute_confirmed_system_action(action_name)


    @staticmethod
    def _is_junk_transcription(text):
        """Filters common whisper.cpp non-speech artifacts ([Música],
        [BLANK_AUDIO], stray punctuation) and near-empty fragments before
        they ever reach the LLM. Small models tend to parrot back a literal
        instruction phrase (e.g. "Normal Text") when given nonsense input
        instead of asking for clarification, so it's cheaper and more
        reliable to catch this here than to prompt-engineer around it."""
        stripped = text.strip()
        if not stripped:
            return True
        if re.fullmatch(r"[\[\(].*[\]\)]?", stripped):
            return True
        alnum = re.sub(r"[^\w]", "", stripped, flags=re.UNICODE)
        normalized = unicodedata.normalize("NFKD", alnum.lower())
        normalized = "".join(c for c in normalized if not unicodedata.combining(c))
        if es_alucinacion(stripped):
            return True
        # Short answers like "sí"/"no" are valid despite being under the
        # general junk-length threshold below — don't let a 2-letter reply
        # get discarded as noise.
        if normalized in {"si", "no", "ok"}:
            return False
        return len(alnum) < 3

    @staticmethod
    def _is_affirmative(text):
        text = text.lower().strip().strip(".!¡¿?")
        affirmative_words = {
            "yes", "yeah", "yep", "confirm", "confirmed", "do it", "go ahead",
            "sure", "okay", "ok", "affirmative",
            "si", "sí", "confirmo", "dale", "hazlo", "claro", "de una",
        }
        return text in affirmative_words or any(
            text.startswith(w) for w in affirmative_words
        )

    # =========================================================================
    # 4. CORE LOGIC
    # =========================================================================

    def safe_main_execution(self):
        try:
            self.warm_up_logic()
            self.tts_active.set()
            self.tts_thread = threading.Thread(target=self._tts_worker, daemon=True)
            self.tts_thread.start()
            
            while True:
                # Fin del turno anterior: los avisos que llegaron mientras tanto (timer) se dicen ya.
                if self.avisos.terminar_turno():
                    self.wait_for_tts()
                # Si una ventana de confirmación acaba de cerrarse sin respuesta,
                # límpiala AQUÍ en vez de dejarla colgada. Antes de este fix,
                # un self.pending_confirmation vencido se quedaba activo y
                # secuestraba en silencio el SIGUIENTE comando del usuario
                # (sin relación alguna): chat_and_respond() veía ese
                # pending_confirmation viejo y trataba la orden nueva como
                # una respuesta tardía, contestando "Se venció el tiempo..."
                # en vez de procesar lo que realmente se dijo. Esto es
                # exactamente lo que pasó en los logs con el segundo
                # "Suspende el computador.".
                if (
                    self.pending_confirmation is not None
                    and time.time() >= self.pending_confirmation_expiry
                ):
                    self.pending_confirmation = None
                    self._say(
                        "Se venció el tiempo para confirmar, así que no hice nada.",
                        log_as_assistant=False,
                    )
                    self.wait_for_tts()
                    self.set_state(BotStates.IDLE, "Listo")
                    continue

                awaiting_confirmation = (
                    self.pending_confirmation is not None
                    and time.time() < self.pending_confirmation_expiry
                )

                motivo_barge = None
                evento_barge = self.barge_watcher is not None and self.barge_watcher.evento.is_set()
                disparo = elegir_disparador(
                    awaiting_confirmation,
                    evento_barge,
                    float(CURRENT_CONFIG.get("follow_up_seconds", 0) or 0),
                    self._hubo_respuesta,
                )
                if disparo == "CONFIRM":
                    if self.exiting:
                        break
                    # Sin wake word: acabamos de preguntar sí/no.
                    trigger_source = "CONFIRM"
                elif disparo == "BARGE":
                    # El vigilante ya interrumpió la respuesta: escuchar de inmediato.
                    motivo_barge = self.barge_watcher.motivo
                    self.barge_watcher.evento.clear()
                    # `interrupted` sigue activa mientras se graba: el TTS cortado la necesita
                    # para callarse. Se baja después de grabar (ver más abajo).
                    trigger_source = "BARGE"
                elif disparo == "FOLLOW":
                    trigger_source = "FOLLOW"
                else:
                    self._hubo_respuesta = False
                    trigger_source = self.detect_wake_word_or_ptt()
                    if trigger_source == "EXIT" or self.exiting:
                        break
                    if self.interrupted.is_set():
                        self.interrupted.clear()
                        self.set_state(BotStates.IDLE, "Reiniciando...")
                        continue

                self.avisos.empezar_turno()
                if trigger_source == "CONFIRM":
                    remaining = max(0, int(self.pending_confirmation_expiry - time.time()))
                    self.set_state(BotStates.LISTENING, f"¡Confirma! (~{remaining}s)")
                elif trigger_source == "FOLLOW":
                    self.set_state(BotStates.LISTENING, "Te sigo escuchando...")
                else:
                    self.set_state(BotStates.LISTENING, "¡Te escucho!")
                
                self.turn_latency = TurnLatency()
                self.dicho_en_turno = []
                self.tts_gain = 1.0
                audio_file = None
                if trigger_source == "PTT":
                    audio_file = self.record_voice_ptt()
                else:
                    if trigger_source == "CONFIRM":
                        no_speech_timeout = float(self.CONFIRMATION_WINDOW_SECONDS)
                    elif trigger_source == "FOLLOW":
                        no_speech_timeout = float(CURRENT_CONFIG.get("follow_up_seconds", 6) or 6)
                    else:
                        no_speech_timeout = float(CURRENT_CONFIG.get("no_speech_timeout", 4.5))
                    preroll_s = preroll_para(trigger_source, motivo_barge, self._barge_confirm_ms())
                    audio_file = self.record_voice_adaptive(
                        no_speech_timeout=no_speech_timeout, preroll_s=preroll_s)
                if trigger_source == "BARGE":
                    # Antes se bajaba la bandera al instante y la frase que sonaba seguía
                    # hasta el final (7,9 s en un log real), encima de lo que decía el usuario.
                    self._esperar_tts_callado(2.0)
                    self.interrupted.clear()
                
                if not audio_file: 
                    self.set_state(BotStates.IDLE, "No escuché nada.")
                    self._hubo_respuesta = False
                    self.turn_latency = None
                    continue
                
                # En un turno de confirmación, sesga whisper hacia el
                # vocabulario pequeño que realmente esperamos (sí/no/etc.)
                # en vez del stt_initial_prompt genérico de config.json.
                # Los clips de 1 palabra son el peor caso para STT (sin
                # contexto para desambiguar) -- así fue como un "sí" claro
                # se transcribió como "C." en pruebas reales.
                confirm_prompt = (
                    "sí, no, confirmo, cancela, dale, hazlo"
                    if trigger_source == "CONFIRM" else None
                )
                user_text = self.transcribe_audio(audio_file, prompt_override=confirm_prompt)
                marcar(self, "stt_listo")
                if not user_text or self._is_junk_transcription(user_text):
                    self.set_state(BotStates.IDLE, "No entendí eso.")
                    self._hubo_respuesta = False
                    self.turn_latency = None
                    continue
                
                self.append_to_text(f"YOU: {user_text}")
                self.interrupted.clear()
                self.chat_and_respond(user_text, img_path=None)
                self._hubo_respuesta = True
                self.wait_for_tts()
                if self.interrupted.is_set() or (
                    self.barge_watcher is not None and self.barge_watcher.evento.is_set()
                ):
                    self._ajustar_memoria_por_interrupcion()
                if self.turn_latency is not None:
                    print(self.turn_latency.linea_log(), flush=True)
                self.turn_latency = None
                    
        except Exception as e:
            traceback.print_exc()
            self.set_state(BotStates.ERROR, f"Error fatal: {str(e)[:40]}")

    def warm_up_logic(self):
        self.set_state(BotStates.WARMUP, "Calentando el cerebro...")

        # El arranque de whisper-server (hasta WHISPER_SERVER_STARTUP_TIMEOUT,
        # sobre todo compilando shaders Vulkan la primera vez) y el warmup de
        # Ollama (hasta ~35s en frío, ver [TIMING] en logs reales) son dos
        # procesos completamente independientes -- uno habla con el server de
        # whisper.cpp, el otro con el server de Ollama. Antes se esperaban en
        # serie (uno después del otro), pagando la SUMA de ambos peores casos
        # (hasta ~80s) antes de que el agente pudiera escuchar. No hay ninguna
        # dependencia entre ellos, así que whisper-server arranca en un hilo
        # de fondo mientras el hilo principal hace la llamada de warmup a
        # Ollama, y se hace join() antes de seguir -- la espera total pasa a
        # ser max(a, b) en vez de a + b.
        whisper_thread = threading.Thread(target=self._start_whisper_server, daemon=True)
        whisper_thread.start()
        piper_thread = threading.Thread(target=fast_tts.warm_up, args=(CURRENT_CONFIG,), daemon=True)
        piper_thread.start()

        try:
            # ollama.generate(prompt="") solo carga los pesos en memoria --
            # con prompt vacío no hay ningún forward pass real, así que
            # nunca ejercita el camino de cómputo real (en este equipo,
            # sobre la iGPU vía Vulkan). Eso dejaba la compilación de
            # shaders/kernels de la PRIMERA llamada real para la primera
            # pregunta del usuario: 35-36s medidos en logs [TIMING] reales
            # (dos sesiones distintas), contra 1.6-3.4s en todas las
            # llamadas siguientes -- el mismo fenómeno de "primer load" que
            # ya documentamos para whisper-server (ver
            # WHISPER_SERVER_STARTUP_TIMEOUT más arriba), pero sin cubrirlo
            # aquí.
            #
            # Fix: calentar con una llamada REPRESENTATIVA de la real --
            # mismo system prompt + TOOL_FEW_SHOT + tools=TOOLS + las
            # mismas OLLAMA_OPTIONS_ROUTE que usa chat_and_respond() -- y
            # descartar la respuesta. El único propósito es pagar ese costo
            # de compilación aquí, durante "Calentando el cerebro" (donde
            # ya estás esperando de todas formas), en vez de en la primera
            # pregunta real.
            warmup_messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                *TOOL_FEW_SHOT,
                {"role": "user", "content": "Hola"},
            ]
            with step_timer(f"Warmup LLM, llamada real (tools, {TEXT_MODEL})"):
                ollama_chat_smart(
                    model=TEXT_MODEL,
                    messages=warmup_messages,
                    tools=TOOLS,
                    stream=False,
                    options=OLLAMA_OPTIONS_ROUTE,
                )
        except Exception as e:
            print(f"Failed to warm up {TEXT_MODEL}: {e}", flush=True)

        whisper_thread.join()
        piper_thread.join()
        self._iniciar_bus_audio()
        self._iniciar_barge_in()
        self._cargar_stt_alterno()
        # Precarga Smart Turn y deja el aviso de fallback (si falta un modelo) al arrancar.
        self._crear_endpointer(float(CURRENT_CONFIG.get("no_speech_timeout", 4.5)))
        self.play_sound(self.get_random_sound(greeting_sounds_dir))
        print("Models loaded.", flush=True)

    def _barge_confirm_ms(self):
        """Voz sostenida para confirmar un corte: configurable; automático según el modo."""
        valor = CURRENT_CONFIG.get("barge_in_confirm_ms")
        if valor is not None:
            return float(valor)
        return 500.0 if CURRENT_CONFIG.get("barge_in") == "parlantes" else 350.0

    def _nuevo_modelo_wake(self):
        """Un modelo de wake word nuevo (estado propio) para el vigilante de barge-in."""
        try:
            if isinstance(self.oww_model, DetectorCabeza):
                return DetectorCabeza.cargar(CURRENT_CONFIG.get("wake_word_head"),
                                             frames=CURRENT_CONFIG.get("wake_word_frames"))
            try:
                return Model(wakeword_model_paths=[WAKE_WORD_MODEL])
            except TypeError:
                return Model(wakeword_models=[WAKE_WORD_MODEL])
        except Exception as e:
            print(f"[BARGE-IN] No se pudo crear el modelo de wake word del vigilante: {e}", flush=True)
            return None

    def _iniciar_barge_in(self):
        """Arranca el vigilante de barge-in si hay bus y el modo no es "off"."""
        modo = str(CURRENT_CONFIG.get("barge_in", "solo_wakeword"))
        if modo == "off":
            return
        if self.audio_bus is None:
            print("[BARGE-IN] Sin bus de audio; barge-in desactivado.", flush=True)
            return
        vad = None
        if modo in ("audifonos", "parlantes"):
            ruta_vad = CURRENT_CONFIG.get("vad_model", "models/silero_vad.onnx")
            if os.path.exists(ruta_vad):
                vad = SileroVAD(ruta_vad, threshold=CURRENT_CONFIG.get("vad_threshold", 0.5))
            else:
                print(f"[BARGE-IN] Falta {ruta_vad}; bajo a solo_wakeword.", flush=True)
                modo = "solo_wakeword"
        feeder = None
        if self.oww_model is not None:
            modelo = self._nuevo_modelo_wake()
            if modelo is not None:
                feeder = WakeWordFeeder(modelo, self.wake_threshold,
                                        pico_min=CURRENT_CONFIG.get("wake_word_pico_min") or 0)
        def frames(ms):
            return max(1, math.ceil(float(ms) / FRAME_MS))
        decider = BargeInDecider(
            duck_frames=frames(CURRENT_CONFIG.get("barge_in_duck_ms", 150)),
            confirm_frames=frames(self._barge_confirm_ms()),
            restore_frames=frames(CURRENT_CONFIG.get("barge_in_restore_ms", 800)),
        )
        carpeta = CURRENT_CONFIG.get("wake_word_save_activations") or ""
        self.barge_watcher = BargeInWatcher(
            self, self.audio_bus, modo, vad, feeder, decider,
            carpeta_activaciones=os.path.join(carpeta, "barge") if carpeta else "")
        self.barge_watcher.start()
        print(f"[BARGE-IN] Modo '{modo}' activo.", flush=True)

    def _iniciar_bus_audio(self):
        """Abre el AudioBus si `audio_bus` está activo; si falla, se queda con el camino anterior."""
        if not CURRENT_CONFIG.get("audio_bus", True):
            return
        bus = AudioBus(device=INPUT_DEVICE_NAME, preferred_rate=CURRENT_CONFIG.get("input_sample_rate"))
        if not bus.start():
            print(f"[AUDIO] Bus no disponible ({bus.error}); usando camino anterior", flush=True)
            return
        self.audio_bus = bus
        if self.oww_model is not None:
            self.wake_feeder = WakeWordFeeder(self.oww_model, self.wake_threshold,
                                              pico_min=CURRENT_CONFIG.get("wake_word_pico_min") or 0)
        print("[AUDIO] Bus de audio activo.", flush=True)

    def _crear_endpointer(self, no_speech_timeout):
        """Endpointer del turno: VAD + Smart Turn si está activado y hay modelos; si no, energía."""
        if CURRENT_CONFIG.get("endpointing") == "vad":
            endpointer = cargar_endpointer_vad(CURRENT_CONFIG, no_speech_timeout)
            if endpointer is not None:
                return endpointer
        return EnergyEndpointer(CURRENT_CONFIG, no_speech_timeout)

    def _start_whisper_server(self):
        """Levanta whisper-server a través del módulo WhisperSTT."""
        self.stt.start_server()
        self.whisper_server_proc = self.stt.server_proc
        self.whisper_server_ready = self.stt.server_ready

    def _stop_whisper_server(self):
        """Detiene whisper-server a través del módulo WhisperSTT."""
        self.stt.stop_server()
        self.whisper_server_proc = None
        self.whisper_server_ready = False


    def detect_wake_word_or_ptt(self):
        if self.audio_bus is not None and self.wake_feeder is not None:
            return wakeword.detect_wake_word_or_ptt_bus(
                self, self.audio_bus, self.wake_feeder,
                carpeta_activaciones=CURRENT_CONFIG.get("wake_word_save_activations") or "")
        return wakeword.detect_wake_word_or_ptt(self, INPUT_DEVICE_NAME, CURRENT_CONFIG, self.wake_threshold)


    def record_voice_adaptive(self, filename="input.wav", no_speech_timeout=None, preroll_s=0.3):
        if self.audio_bus is not None:
            nst = float(no_speech_timeout if no_speech_timeout is not None
                        else CURRENT_CONFIG.get("no_speech_timeout", 4.5))
            self._descartar_oyente()
            oyente = None
            if self.stt_nemotron is not None:
                from audio.stt_nemotron import TranscriptorEnVivo
                oyente = TranscriptorEnVivo(self.stt_nemotron)
            ruta = recorder.record_from_bus(self, self.audio_bus, self._crear_endpointer(nst),
                                            CURRENT_CONFIG, filename, preroll_s=preroll_s,
                                            oyente=oyente, oyente_margen_frames=round(
                                                float(CURRENT_CONFIG.get("nemotron_margen_ms", 640)) / 32))
            if ruta and oyente is not None:
                self._oyente_stt = oyente
            elif oyente is not None:
                oyente.descartar()
            return ruta
        return recorder.record_voice_adaptive(
            self,
            INPUT_DEVICE_NAME,
            CURRENT_CONFIG,
            filename,
            no_speech_timeout=no_speech_timeout,
        )

    def record_voice_ptt(self, filename="input.wav"):
        if self.audio_bus is not None:
            return recorder.record_voice_ptt_bus(self, self.audio_bus, filename)
        return recorder.record_voice_ptt(self, INPUT_DEVICE_NAME, CURRENT_CONFIG, filename)

    def _cargar_stt_alterno(self):
        """Carga Parakeet o Nemotron si stt_engine lo pide; si falta el modelo o falla, queda whisper."""
        motor = CURRENT_CONFIG.get("stt_engine")
        if motor not in ("parakeet", "nemotron"):
            return
        ruta = CURRENT_CONFIG.get(f"{motor}_dir") or ""
        if not os.path.isdir(ruta):
            print(f"[STT] Falta {ruta}; usando whisper.", flush=True)
            return
        try:
            with step_timer(f"Carga de {motor}"):
                if motor == "parakeet":
                    from audio.stt_parakeet import ParakeetSTT
                    self.stt_parakeet = ParakeetSTT(ruta)
                else:
                    from audio.stt_nemotron import NemotronSTT
                    self.stt_nemotron = NemotronSTT(ruta, idioma=CURRENT_CONFIG.get("nemotron_idioma") or None)
            print(f"[STT] {motor} activo (whisper queda de respaldo).", flush=True)
        except Exception as e:
            print(f"[STT] No se pudo cargar {motor} ({e}); usando whisper.", flush=True)
            self.stt_parakeet = self.stt_nemotron = None

    def _decir_aviso(self, msg):
        """Dice un aviso fuera de turno: sonido de atención y el texto por la cola del TTS."""
        with self.tts_queue_lock:
            self.tts_queue.append(msg)
        self.play_sound(self.get_random_sound(ack_sounds_dir))

    def _descartar_oyente(self):
        oyente, self._oyente_stt = self._oyente_stt, None
        if oyente is not None:
            oyente.descartar()

    def transcribe_audio(self, filename, prompt_override=None):
        """Transcribe con el motor alterno si está activo; whisper para confirmaciones (prompt) y de respaldo.

        Con Nemotron y el bus de audio, el texto ya se fue calculando durante la grabación
        (`_oyente_stt`); aquí solo se cierra. En PTT se transcribe el archivo.
        """
        oyente, self._oyente_stt = self._oyente_stt, None
        if prompt_override:
            # Confirmación (sí/no): si Nemotron ya entendió una respuesta clara, no se espera a
            # whisper (tardó 8,4 s en un «no» el 2026-12-03). Si no está claro, whisper con el prompt.
            if oyente is not None:
                with step_timer("Transcripción, Nemotron (en vivo)"):
                    texto = oyente.terminar()
                if texto and respuesta_confirmacion(texto) is not None:
                    print(f"Heard (Nemotron): '{texto}'", flush=True)
                    return texto
            return self.stt.transcribe(filename, prompt_override=prompt_override)
        texto, motor = None, None
        if oyente is not None:
            motor = "Nemotron"
            with step_timer("Transcripción, Nemotron (en vivo)"):
                texto = oyente.terminar()
        elif self.stt_nemotron is not None:
            motor = "Nemotron"
            texto = self.stt_nemotron.transcribe(filename)
        elif self.stt_parakeet is not None:
            motor = "Parakeet"
            texto = self.stt_parakeet.transcribe(filename)
        if texto:
            print(f"Heard ({motor}): '{texto}'", flush=True)
        if texto or motor is None:
            return texto or self.stt.transcribe(filename)
        pico_turno = self._pico_wav(filename)
        if not respaldo_permitido(pico_turno, CURRENT_CONFIG.get("stt_respaldo_pico_min")):
            print(f"[STT] {motor} no devolvió texto y el audio es muy bajo (pico {pico_turno:.3f}); "
                  "sin reintento con whisper.", flush=True)
            return None
        print(f"[STT] {motor} no devolvió texto; reintento con whisper.", flush=True)
        texto = self.stt.transcribe(filename)
        if texto and es_alucinacion_de_respaldo(texto):
            print(f"[STT] Whisper devolvió «{texto}» donde {motor} no oyó nada: se descarta (ruido).", flush=True)
            return None
        return texto

    @staticmethod
    def _pico_wav(filename):
        """Pico del WAV del turno (sin desfase de continua); 1.0 si no se puede leer (no bloquea)."""
        try:
            from audio.stt_nemotron import leer_wav_mono
            return pico(leer_wav_mono(filename)[0])
        except Exception as e:
            print(f"[STT] No se pudo medir el nivel de {filename}: {e}", flush=True)
            return 1.0


    def _grab_camera_frame(self):
        """Generic V4L2 capture (replaces rpicam-still, which only exists on
        Raspberry Pi OS/libcamera). Many UVC webcams expose more than one
        /dev/video* node (one real capture node, one metadata-only node), so
        this probes indices instead of assuming 0. The last working index is
        cached and tried first; if it ever stops working (camera unplugged/
        replugged into a different node) it falls back to a full re-probe
        automatically."""
        candidates = list(range(5))
        if self._camera_index is not None and self._camera_index in candidates:
            candidates.remove(self._camera_index)
            candidates.insert(0, self._camera_index)

        for idx in candidates:
            cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

            frame = None
            # Discard the first few frames: auto-exposure/auto-white-balance
            # on most UVC webcams hasn't settled yet and the very first
            # frame often comes back black or blown out.
            for _ in range(5):
                ok, frame = cap.read()
                if not ok:
                    frame = None
                    break
            cap.release()

            if frame is not None:
                self._camera_index = idx
                return frame

        self._camera_index = None
        return None

    def capture_image(self):
        self.set_state(BotStates.CAPTURING, "Observando...")
        try:
            frame = self._grab_camera_frame()
            if frame is None:
                print("Camera Error: no /dev/video* device returned a usable frame", flush=True)
                return None
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            rotation = CURRENT_CONFIG.get("camera_rotation", 0)
            if rotation != 0:
                img = img.rotate(rotation, expand=True) 
            img.save(BMO_IMAGE_FILE)
            return BMO_IMAGE_FILE
        except Exception as e:
            print(f"Camera Error: {e}")
            return None

    # =========================================================================
    # 5. CHAT & RESPOND
    # =========================================================================

    def _say(self, text, img_path=None, log_as_assistant=True):
        """Speak `text` right now: pushes it to the on-screen log + TTS
        queue. Small helper so every response branch below doesn't repeat
        the same four lines."""
        self.thinking_sound_active.clear()
        self.set_state(BotStates.SPEAKING, "Hablando...", cam_path=img_path)
        self.append_to_text("BOT: ", newline=False)
        self.append_to_text(text, newline=True)
        with self.tts_queue_lock:
            self.tts_queue.append(text)
        if log_as_assistant:
            self._guardar_respuesta_asistente(text)

    @staticmethod
    def _split_complete_sentences(buf):
        """Extrae oraciones completas (ver core/text_split.py)."""
        return dividir_para_tts(buf, False, 0)

    def _decir_frase_puente(self):
        """Corta el sonido de pensar y encola una frase de espera (la llama PuenteHablado)."""
        self.thinking_sound_active.clear()
        frase = elegir_frase_puente(FRASES_PUENTE, self._ultima_frase_puente)
        self._ultima_frase_puente = frase
        print(f"[PUENTE] {frase}", flush=True)
        self._enqueue_spoken_sentence(frase)

    def _enqueue_spoken_sentence(self, sentence, img_path=None):
        clean_sentence = sentence.strip()
        if clean_sentence and re.search(r"[a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ]", clean_sentence):
            with self.tts_queue_lock:
                self.tts_queue.append(clean_sentence)

    def _stream_llm_to_tts(self, model_name, messages, options, img_path=None, tools_arg=None):
        """Ejecuta ollama_chat_smart(..., stream=True) enviando oraciones completas al TTS en tiempo real.

        Si `tools_arg` se pasa y el modelo emite `tool_calls`, devuelve `(tool_calls, None)` sin hablar.
        En caso contrario, devuelve `(None, full_text)`.
        """
        call_kwargs = dict(
            model=model_name,
            messages=messages,
            stream=True,
            options=options,
        )
        if tools_arg:
            call_kwargs["tools"] = tools_arg

        stream = ollama_chat_smart(**call_kwargs)
        puente = None
        bridge_ms = int(CURRENT_CONFIG.get("bridge_after_ms", 0) or 0)
        if tools_arg and bridge_ms > 0:
            puente = PuenteHablado(self, bridge_ms / 1000.0)
            puente.iniciar()
        try:
            return self._consumir_stream_llm(stream, tools_arg, img_path, puente)
        finally:
            if puente is not None:
                puente.cancelar()

    def _consumir_stream_llm(self, stream, tools_arg, img_path, puente):
        """Recorre el stream del LLM: habla por oraciones o junta tool_calls (ver _stream_llm_to_tts)."""
        full_response_buffer = ""
        sentence_buffer = ""
        collected_tool_calls = []
        started_speaking = False

        for chunk in stream:
            if self.interrupted.is_set():
                break
            msg = chunk.get("message") or {}
            if msg.get("content") or msg.get("tool_calls"):
                marcar(self, "llm_primer_token")
            chunk_tools = msg.get("tool_calls") or []
            if chunk_tools:
                collected_tool_calls.extend(chunk_tools)
                if puente is not None:
                    puente.hay_tools()
            content = msg.get("content") or ""
            if not content or collected_tool_calls:
                continue

            full_response_buffer += content
            sentence_buffer += content

            # Si hay tools activas, esperamos al menos a cerrar la primera oración antes de hablar
            # para no emitir texto accidental si el modelo decide llamar una tool.
            complete, sentence_buffer = dividir_para_tts(
                sentence_buffer, not started_speaking, int(CURRENT_CONFIG.get("tts_first_chunk_words", 6) or 0))
            if complete:
                self.thinking_sound_active.clear()
                if not started_speaking:
                    self.set_state(BotStates.SPEAKING, "Hablando...", cam_path=img_path)
                    self.append_to_text("BOT: ", newline=False)
                    started_speaking = True
                    if puente is not None:
                        puente.hablo()
                for sent in complete:
                    self._stream_to_text(sent + " ")
                    self._enqueue_spoken_sentence(sent, img_path=img_path)
            elif not tools_arg and not started_speaking:
                self.thinking_sound_active.clear()

        if collected_tool_calls:
            return collected_tool_calls, None

        # Granite a veces escribe la llamada como texto («que_sabes_de_mi{}»): se ejecuta como
        # llamada en vez de leerla en voz alta («quesabesdemi», 2026-12-03).
        if not started_speaking:
            escrita = llamada_en_texto(full_response_buffer, tools_arg or TOOLS)
            if escrita and tools_arg:
                print(f"[TOOLS] Llamada escrita como texto: {full_response_buffer.strip()!r} -> {escrita[0]}",
                      flush=True)
                return [{"function": {"name": escrita[0], "arguments": escrita[1]}}], None
            if escrita:
                # Sin tools (p. ej. tras la guarda de evidencia) no hay a quién pasársela.
                print(f"[TOOLS] Llamada escrita como texto sin tools: {full_response_buffer.strip()!r}; "
                      "se pide repetir.", flush=True)
                sentence_buffer = full_response_buffer = "Perdón, no te entendí bien. ¿Me lo repites?"

        tail = sentence_buffer.strip()
        if tail and not self.interrupted.is_set():
            self.thinking_sound_active.clear()
            if not started_speaking:
                self.set_state(BotStates.SPEAKING, "Hablando...", cam_path=img_path)
                self.append_to_text("BOT: ", newline=False)
                started_speaking = True
                if puente is not None:
                    puente.hablo()
            self._stream_to_text(tail)
            self._enqueue_spoken_sentence(tail, img_path=img_path)

        if not started_speaking and not self.interrupted.is_set():
            self._say("...", img_path=img_path, log_as_assistant=False)
            full_response_buffer = "..."
        elif started_speaking:
            self.append_to_text("")

        return None, full_response_buffer.strip()

    def _handle_tool_result(self, tool_name, args, text, img_path=None):
        """Ejecuta un tool call (por atajo o por LLM) y maneja su respuesta."""
        self.session_memory.append({"role": "user", "content": text})
        with step_timer(f"Tool call ({tool_name})"):
            tool_result = self.execute_action_and_get_result(tool_name, args)

        if tool_result == "IMAGE_CAPTURE_TRIGGERED":
            new_img_path = self.capture_image()
            if new_img_path:
                self.chat_and_respond(text, img_path=new_img_path)
                return
            self._say("No pude tomar la foto.", img_path=img_path, log_as_assistant=False)

        elif tool_result == "INVALID_ACTION":
            self._say("No estoy seguro de cómo hacer eso.", img_path=img_path, log_as_assistant=False)

        elif tool_result == "SEARCH_EMPTY":
            self._say("Busqué, pero no encontré nada sobre eso.", img_path=img_path, log_as_assistant=False)

        elif tool_result == "SEARCH_ERROR":
            self._say("No puedo conectarme a internet en este momento.", img_path=img_path, log_as_assistant=False)

        elif tool_result and tool_result.startswith("CONFIRM_ACTION::"):
            action_name = tool_result.split("::", 1)[1]
            friendly = {
                "system_shutdown": "apague el computador",
                "system_reboot": "reinicie el computador",
                "system_suspend": "ponga el computador a dormir",
            }.get(action_name, action_name)
            self._say(
                f"¿Seguro que quieres que {friendly}? Di 'sí' dentro de "
                f"{self.CONFIRMATION_WINDOW_SECONDS} segundos para confirmar.",
                img_path=img_path, log_as_assistant=False,
            )
            self.wait_for_tts()
            self.pending_confirmation = action_name
            self.pending_confirmation_expiry = time.time() + self.CONFIRMATION_WINDOW_SECONDS
            self.set_state(BotStates.IDLE, "Listo")
            return

        elif tool_result and tool_result.startswith(
            ("TIME_RESULT::", "BATTERY_RESULT::", "CALC_RESULT::", "TIMER_RESULT::")
        ):
            self._say(tool_result.split("::", 1)[1], img_path=img_path, log_as_assistant=False)

        elif tool_result and tool_result.startswith("CALC_ERROR::"):
            self._say("No pude calcular eso, perdón.", img_path=img_path, log_as_assistant=False)

        elif tool_result and tool_result.startswith("TIMER_ERROR::"):
            self._say(tool_result.split("::", 1)[1], img_path=img_path, log_as_assistant=False)

        elif tool_result and tool_result.startswith("SAY::"):
            self._say(tool_result[len("SAY::"):], img_path=img_path, log_as_assistant=False)

        elif tool_result:
            is_deep = tool_result.startswith("DEEP RESEARCH RESULTS")
            if is_deep:
                summary_prompt = [
                    {"role": "system", "content": (
                        "You are BMO, a spoken assistant, summarizing deep research notes "
                        "from several web sources. Use ONLY the facts in the notes below -- "
                        "never invent a name, date, or claim not explicitly there. If sources "
                        "disagree or offer different opinions, say so explicitly (e.g. 'unas "
                        "fuentes dicen X, otras dicen Y'). If the notes do not answer the "
                        "question, say briefly that you did not find it. Never mention the "
                        "notes, the search results, or the words RESULT or notes. Answer in 3-6 "
                        "short, spoken-friendly sentences in the SAME language as the user's "
                        "question. Output plain spoken text only (no markdown, no bullet "
                        "points, no numbered lists, no emojis, no URLs)."
                    )},
                    {"role": "user", "content": f"Research notes:\n{tool_result}\n\nQuestion: {text}"}
                ]
                options = OLLAMA_OPTIONS_DEEP_RESEARCH
                thinking_msg = "Investigando a fondo..."
            else:
                summary_prompt = [
                    {"role": "system", "content": (
                        # Antes decía «RESULT» y el modelo lo repetía en voz alta («No hay
                        # información en RESULT…», 6/6 sin datos); así, 0/6 (2026-12-03).
                        "You are BMO, a spoken assistant. Answer the user's question using "
                        "ONLY the facts in the web search notes below. Do not add any name, "
                        "date, number, or claim that is not in the notes. If the notes do not "
                        "answer the question, say briefly that you did not find it (e.g. 'No "
                        "encontré información sobre eso.'). Never mention the notes, the "
                        "search results, sources, or the words RESULT or notes. Answer in 1-3 "
                        "short, spoken-friendly sentences in the SAME language as the user's "
                        "question. Output plain spoken text only (no markdown, no bullet "
                        "points, no numbered lists, no emojis, no URLs)."
                    )},
                    {"role": "user", "content": f"Web search notes:\n{tool_result}\n\nQuestion: {text}"}
                ]
                options = OLLAMA_OPTIONS_CHAT
                thinking_msg = "Leyendo..."

            self.set_state(BotStates.THINKING, thinking_msg)
            self.thinking_sound_active.set()

            with step_timer(f"LLM resumen de resultados ({TEXT_MODEL})"):
                _, final_text = self._stream_llm_to_tts(
                    TEXT_MODEL, summary_prompt, options, img_path=img_path
                )
            if final_text:
                self._guardar_respuesta_asistente(final_text)

        self.wait_for_tts()
        self.set_state(BotStates.IDLE, "Listo")

    def _run_tool_and_respond(self, tool_name, args, text, img_path=None):
        """Ejecuta un tool call y produce la respuesta hablada correspondiente."""
        self._handle_tool_result(tool_name, args, text, img_path=img_path)

    def _try_tool_shortcuts(self, text, img_path=None):
        """Atajo determinístico ANTES de llamar al LLM (los modelos de 1-3B no
        siempre eligen bien el tool solos). Devuelve True si ejecutó un tool.

        Modo genérico (por defecto): las frases las trae cada tool en el
        registro (ver tools/registry.py::match_shortcut). Modo legacy
        ("generic_tools_enabled": false): los dos atajos fijos de antes.
        Solo aplica al camino de texto; el flujo de visión no usa tools.
        """
        if img_path is not None:
            return False

        if CURRENT_CONFIG.get("generic_tools_enabled", True):
            hit = tools.match_shortcut(text, CURRENT_CONFIG)
            if hit:
                tool_name, args = hit
                print(f"[SHORTCUT] {tool_name} {args}", flush=True)
                self._run_tool_and_respond(tool_name, args, text, img_path=None)
                return True
            return False

        # --- LEGACY ---
        if CURRENT_CONFIG.get("deep_research_enabled", True):
            deep_query = extract_deep_research_query(text)
            if deep_query:
                self._run_tool_and_respond("deep_research", {"query": deep_query}, text, img_path=None)
                return True
        yt_query, yt_matched = extract_youtube_query(text)
        if yt_matched:
            self._run_tool_and_respond("open_youtube", {"query": yt_query}, text, img_path=None)
            return True
        return False

    def _recent_chat_context(self):
        """Devuelve un subconjunto acotado de session_memory si chat_memory está activo."""
        if not CURRENT_CONFIG.get("chat_memory", True):
            return []
        max_turns = max(0, int(CURRENT_CONFIG.get("chat_memory_turns", 2)))
        if max_turns == 0:
            return []
        return contexto_reciente(self.session_memory, max_turns)

    def chat_and_respond(self, text, img_path=None):
        # Handle a pending yes/no confirmation for a destructive system
        # action before doing anything else (including waking the LLM).
        if self.turn_latency and self.pending_confirmation:
            self.turn_latency.set_ruta("confirmacion")
        if self.pending_confirmation:
            action_name = self.pending_confirmation
            self.pending_confirmation = None
            if time.time() > self.pending_confirmation_expiry:
                fallback_text = "Se venció el tiempo para confirmar, así que no hice nada."
            elif (respuesta_confirmacion(text) or ("si" if self._is_affirmative(text) else "no")) == "si":
                fallback_text = self._execute_system_action(action_name)
            else:
                fallback_text = "Listo, cancelado."
            self._say(fallback_text, img_path=img_path)
            self.wait_for_tts()
            self.set_state(BotStates.IDLE, "Listo")
            return

        _reset_memory_phrases = (
            "forget everything", "reset memory",
            "olvida todo", "olvida la memoria", "borra la memoria",
            "borra todo", "reinicia la memoria",
        )
        if any(p in text.lower() for p in _reset_memory_phrases):
            self.session_memory = []
            self.permanent_memory = [{"role": "system", "content": SYSTEM_PROMPT}]
            self.save_chat_history()
            self._say("Listo, borré la memoria.", log_as_assistant=False)
            self.wait_for_tts()
            self.set_state(BotStates.IDLE, "Memoria borrada")
            return

        if self._try_tool_shortcuts(text, img_path):
            if self.turn_latency:
                self.turn_latency.set_ruta("atajo")
            return

        if self.turn_latency:
            self.turn_latency.set_ruta("llm")
        model_to_use = VISION_MODEL if img_path else TEXT_MODEL
        self.set_state(BotStates.THINKING, "Pensando...", cam_path=img_path)

        self._iniciar_sonidos_pensando()

        try:
            # --- VISION PATH ---
            if img_path:
                messages = [{"role": "user", "content": text, "images": [img_path]}]
                try:
                    with step_timer(f"LLM visión ({model_to_use})"):
                        _, full_text = self._stream_llm_to_tts(
                            model_to_use, messages, OLLAMA_OPTIONS_CHAT, img_path=img_path
                        )
                except Exception as e:
                    if not es_modelo_ausente(e):
                        raise
                    full_text = aviso_modelo_ausente(model_to_use)
                    self.speak(full_text)
                if full_text:
                    self._guardar_respuesta_asistente(full_text)
                self.wait_for_tts()
                self.set_state(BotStates.IDLE, "Listo")
                return

            # --- TEXT PATH: native tool-calling + streaming de texto plano ---
            user_msg = {"role": "user", "content": text}
            recent_turns = self._recent_chat_context()
            messages = [self.permanent_memory[0], *TOOL_FEW_SHOT, *recent_turns, user_msg]

            tool_calls = None
            final_text = None
            used_fallback_plain = False

            if self.tools_supported:
                try:
                    with step_timer(f"LLM decisión/tool-routing ({model_to_use})"):
                        tool_calls, final_text = self._stream_llm_to_tts(
                            model_to_use,
                            messages,
                            OLLAMA_OPTIONS_ROUTE,
                            img_path=img_path,
                            tools_arg=TOOLS,
                        )
                except ollama.ResponseError as e:
                    if "does not support tools" in str(e).lower():
                        self.tools_supported = False
                        used_fallback_plain = True
                        print("=" * 70, flush=True)
                        print(f"[TOOLS DISABLED] '{model_to_use}' does not support "
                              f"native tool-calling. Falling back to plain chat — "
                              f"time/search/battery/system tools will NOT work "
                              f"until you switch text_model in config.json to a "
                              f"model with tool support (e.g. qwen2.5:1.5b).",
                              flush=True)
                        print("=" * 70, flush=True)
                    else:
                        raise
            else:
                used_fallback_plain = True

            if used_fallback_plain:
                with step_timer(f"LLM chat plano/sin tools ({model_to_use})"):
                    _, final_text = self._stream_llm_to_tts(
                        model_to_use,
                        messages,
                        OLLAMA_OPTIONS_CHAT,
                        img_path=img_path,
                    )

            # Guarda de certeza: un modelo de 3B elige un tool aunque la frase no tenga nada
            # que ver (con texto mal transcrito, o incluso con una pregunta normal). Si lo que
            # dijiste no menciona nada propio de ese tool, no se ejecuta: se responde como
            # conversación normal. Los atajos por frase no pasan por aquí.
            if tool_calls:
                nombre_llm = ((tool_calls[0].get("function") or {}).get("name") or "")
                if not tools.tiene_evidencia(nombre_llm, text):
                    print(f"[GUARDA] El LLM eligió '{nombre_llm}' pero '{text}' no menciona nada "
                          f"relacionado; no se ejecuta, se responde como conversación.", flush=True)
                    with step_timer(f"LLM chat plano tras guarda ({model_to_use})"):
                        _, final_text = self._stream_llm_to_tts(
                            model_to_use, messages, OLLAMA_OPTIONS_CHAT, img_path=img_path,
                        )
                    tool_calls = None

            self.thinking_sound_active.clear()

            if not tool_calls:
                self.session_memory.append(user_msg)
                if final_text:
                    self._guardar_respuesta_asistente(final_text)
                self.wait_for_tts()
                self.set_state(BotStates.IDLE, "Listo")
                return

            call = tool_calls[0]
            fn = call.get('function', {}) or {}
            tool_name = fn.get('name', '')
            raw_args = fn.get('arguments', {})
            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args)
                except Exception:
                    raw_args = {}
            args = raw_args if isinstance(raw_args, dict) else {}

            self._handle_tool_result(tool_name, args, text, img_path=img_path)

        except Exception as e:
            print(f"LLM Error: {e}")
            self.set_state(BotStates.ERROR, "¡Se colgó el cerebro!")

    def wait_for_tts(self):
        return tts_piper.wait_for_tts(self)

    def _tts_worker(self):
        while not self.exiting:
            text = None
            with self.tts_queue_lock:
                if self.tts_queue:
                    text = self.tts_queue.pop(0)
                    self.tts_active.set()
            if text:
                try:
                    self.speak(text)
                finally:
                    self.tts_active.clear()
            else:
                time.sleep(0.03)

    def speak(self, text):
        return fast_tts.speak(self, CURRENT_CONFIG, text)

    def _iniciar_sonidos_pensando(self):
        """Arranca el bucle de sonidos de «pensando», salvo que esté apagado o ya haya uno vivo.

        Antes se lanzaba un hilo nuevo en cada turno aunque el anterior siguiera (dormido o
        sonando), y dos bucles a la vez fueron parte del segfault del 2026-12-03.
        """
        if not CURRENT_CONFIG.get("thinking_sounds", True):
            return
        self.thinking_sound_active.set()
        hilo = getattr(self, "_hilo_pensando", None)
        if hilo is not None and hilo.is_alive():
            return
        self._hilo_pensando = threading.Thread(target=self._run_thinking_sound_loop, daemon=True)
        self._hilo_pensando.start()

    def _run_thinking_sound_loop(self):
        return tts_piper._run_thinking_sound_loop(self)

    def get_random_sound(self, directory):
        return tts_piper.get_random_sound(self, directory)

    def play_sound(self, file_path):
        return fast_tts.play_sound(self, file_path)

    def load_chat_history(self):
        return load_chat_history(MEMORY_FILE, SYSTEM_PROMPT)

    def save_chat_history(self):
        save_chat_history(MEMORY_FILE, self.permanent_memory, self.session_memory)

if __name__ == "__main__":
    print("--- SYSTEM STARTING ---", flush=True)
    root = tk.Tk()
    app = BotGUI(root)
    root.mainloop()
