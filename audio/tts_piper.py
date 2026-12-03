"""Síntesis de voz (Piper) y reproducción de efectos de sonido.

Las funciones reciben `ctx` (la instancia de BotGUI) para leer/escribir
estado compartido (tts_queue, tts_active, interrupted, current_audio_process,
current_volume, thinking_sound_active), siguiendo el mismo patrón que
audio/wakeword.py y audio/recorder.py.
"""
import os
import re
import time
import random
import subprocess
import wave
import numpy as np
import scipy.signal
import sounddevice as sd

from core.timing import step_timer

THINKING_SOUNDS_DIR = "sounds/thinking_sounds"


def wait_for_tts(ctx):
    while ctx.tts_queue or ctx.tts_active.is_set():
        if ctx.interrupted.is_set(): break
        time.sleep(0.1)

def _tts_worker(ctx, config):
    while True:
        text = None
        with ctx.tts_queue_lock:
            if ctx.tts_queue: 
                text = ctx.tts_queue.pop(0)
                ctx.tts_active.set() 
        if text: 
            speak(ctx, config, text)
            ctx.tts_active.clear() 
        else: time.sleep(0.05)

def speak(ctx, config, text):
    clean = re.sub(r"[^\w\s,.!?:-]", "", text)
    if not clean.strip(): return
    
    print(f"[PIPER SPEAKING] '{clean}'", flush=True)
    voice_model = config.get("voice_model", "piper/en_GB-semaine-medium.onnx")
    
    try:
        with step_timer("TTS (Piper, síntesis + reproducción)"):
            ctx.current_audio_process = subprocess.Popen(
                ["./piper/piper", "--model", voice_model, "--output-raw"], 
                stdin=subprocess.PIPE, 
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL
            )
        
            ctx.current_audio_process.stdin.write(clean.encode() + b'\n')
            ctx.current_audio_process.stdin.close() 

            try:
                device_info = sd.query_devices(kind='output')
                native_rate = int(device_info['default_samplerate'])
            except:
                native_rate = 48000 

            PIPER_RATE = 22050
            use_native_rate = False
        
            try:
                sd.check_output_settings(device=None, samplerate=PIPER_RATE)
            except:
                use_native_rate = True

            with sd.RawOutputStream(samplerate=native_rate if use_native_rate else PIPER_RATE, 
                                    channels=1, dtype='int16', 
                                    device=None, latency='low', blocksize=2048) as stream:
                was_interrupted = False
                while True:
                    if ctx.interrupted.is_set():
                        was_interrupted = True
                        break
                    data = ctx.current_audio_process.stdout.read(4096)
                    if not data: break 
                
                    audio_chunk = np.frombuffer(data, dtype=np.int16)
                    if len(audio_chunk) > 0:
                        ctx.current_volume = np.max(np.abs(audio_chunk))
                        if use_native_rate:
                            num_samples = int(len(audio_chunk) * (native_rate / PIPER_RATE))
                            audio_chunk = scipy.signal.resample(audio_chunk, num_samples).astype(np.int16)
                        stream.write(audio_chunk.tobytes())
                    else:
                        ctx.current_volume = 0
                if not was_interrupted:
                    # stream.write() puede devolver el control antes de
                    # que el último bloque termine de sonar en el
                    # hardware. Salir del `with` ahora llamaría a
                    # close(), que -- si el stream sigue "activo" --
                    # descarta ese resto como abort(), cortando la
                    # última sílaba. stream.stop() bloquea solo lo que
                    # falta (normalmente unas decenas de ms con
                    # blocksize=2048), en vez del sleep(0.5) fijo que
                    # había antes -- que sumaba hasta medio segundo
                    # MUERTO por cada frase (varias por respuesta larga)
                    # para cubrir ese mismo margen a ciegas. Si te
                    # interrumpieron a media frase no queremos esperar
                    # nada: por eso el `if not was_interrupted`.
                    stream.stop()
                
    except Exception as e:
        print(f"Audio Error: {e}")
    finally:
        ctx.current_volume = 0 
        if ctx.current_audio_process:
            if ctx.current_audio_process.stdout: ctx.current_audio_process.stdout.close()
            if ctx.current_audio_process.poll() is None: ctx.current_audio_process.terminate()
            ctx.current_audio_process = None

def _run_thinking_sound_loop(ctx):
    time.sleep(0.5)
    while ctx.thinking_sound_active.is_set():
        sound = get_random_sound(ctx, THINKING_SOUNDS_DIR)
        if sound: play_sound(ctx, sound)
        for _ in range(50):
            if not ctx.thinking_sound_active.is_set(): return
            time.sleep(0.1)

def get_random_sound(ctx, directory):
    if os.path.exists(directory):
        files = [f for f in os.listdir(directory) if f.endswith(".wav")]
        return os.path.join(directory, random.choice(files)) if files else None
    return None

def play_sound(ctx, file_path):
    if not file_path or not os.path.exists(file_path): return
    try:
        with wave.open(file_path, 'rb') as wf:
            file_sr = wf.getframerate()
            data = wf.readframes(wf.getnframes())
            audio = np.frombuffer(data, dtype=np.int16)

        # Misma salida que el TTS (output_device), para que la cancelación de eco también cubra
        # los sonidos de «pensando».
        device = (getattr(ctx, 'config', None) or {}).get('output_device')
        try:
            device_info = sd.query_devices(kind='output') if device is None else sd.query_devices(device)
            native_rate = int(device_info['default_samplerate'])
        except:
            native_rate = 48000 

        playback_rate = file_sr
        try:
            sd.check_output_settings(device=device, samplerate=file_sr)
        except:
            playback_rate = native_rate
            num_samples = int(len(audio) * (native_rate / file_sr))
            audio = scipy.signal.resample(audio, num_samples).astype(np.int16)

        sd.play(audio, playback_rate, device=device)
        sd.wait() 
    except: pass

