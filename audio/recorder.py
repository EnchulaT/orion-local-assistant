"""Grabación de audio: modo adaptativo (VAD por silencio) y modo PTT
(push-to-talk), más el guardado del buffer a .wav.

Las funciones reciben `ctx` (la instancia de BotGUI) para leer/escribir
estado compartido (exiting, recording_active, play_sound, get_random_sound),
siguiendo el mismo patrón que audio/wakeword.py y tools.execute_tool(...).
"""
import time
import wave
import numpy as np
import sounddevice as sd

from core.timing import step_timer
from audio.device_utils import choose_input_samplerate

ACK_SOUNDS_DIR = "sounds/ack_sounds"


def record_voice_adaptive(ctx, input_device_name, config, filename="input.wav"):
    print("Recording (Adaptive)...", flush=True)
    # 0.5s heredado de la era Raspberry Pi ("hardware contention causes
    # freezes" en los comentarios originales de sd.stop() más abajo).
    # Bajado a 0.15s para esta laptop (sin esa contención conocida) --
    # si notas cortes o congelamientos de audio al empezar a grabar,
    # esto es lo primero que hay que subir de vuelta.
    time.sleep(0.15)
    samplerate = choose_input_samplerate(input_device_name, config.get("input_sample_rate"))

    configured_threshold = config.get("silence_threshold", 0.006)
    silence_duration = config.get("silence_duration", 0.9)
    max_record_time = config.get("max_record_time", 30.0)
    calibration_seconds = config.get("noise_calibration_seconds", 0.25)
    buffer = []
    silent_chunks = 0
    chunk_duration = 0.05 
    chunk_size = int(samplerate * chunk_duration)
    
    num_silent_chunks = max(1, int(silence_duration / chunk_duration))
    max_chunks = int(max_record_time / chunk_duration)
    num_calibration_chunks = max(1, int(calibration_seconds / chunk_duration))
    recorded_chunks = 0
    silence_started = False
    calibration_levels = []
    # Starts at the configured value; refined once the calibration
    # window (below) closes. Used as a fallback if calibration ever
    # comes back empty.
    effective_threshold = configured_threshold

    def callback(indata, frames, time_info, status):
        nonlocal silent_chunks, recorded_chunks, silence_started, effective_threshold
        volume_norm = np.linalg.norm(indata) / np.sqrt(len(indata))
        buffer.append(indata.copy())
        recorded_chunks += 1

        # First ~0.25s: measure the room's ambient noise instead of
        # assuming a fixed magic number. This replaces the old blind
        # "skip the first 5 chunks" warmup with the same warmup time,
        # now used on purpose.
        if recorded_chunks <= num_calibration_chunks:
            calibration_levels.append(volume_norm)
            return
        if recorded_chunks == num_calibration_chunks + 1:
            noise_floor = float(np.mean(calibration_levels)) if calibration_levels else 0.0
            # Whichever is higher: your configured floor, or ~2x the
            # measured ambient noise. A noisy room raises the bar for
            # "silence" so it doesn't take max_record_time to trigger;
            # a quiet room keeps the sensitive configured default.
            effective_threshold = max(configured_threshold, noise_floor * 2.0)

        if volume_norm < effective_threshold:
            silent_chunks += 1
            if silent_chunks >= num_silent_chunks: silence_started = True
        else: silent_chunks = 0

    try:
        with step_timer("Grabación (adaptativa)"):
            # Explicitly close stream if it exists to free hardware
            sd.stop()
            time.sleep(0.05)  # bajado de 0.2s, mismo motivo que arriba

            with sd.InputStream(samplerate=samplerate, channels=1, callback=callback,
                                device=input_device_name, blocksize=chunk_size):
                while not silence_started and recorded_chunks < max_chunks:
                    if ctx.exiting:
                        break
                    sd.sleep(int(chunk_duration * 1000))
    except Exception as e: 
        print(f"[AUDIO ERROR] Adaptive Recording Failed: {e}", flush=True)
        return None 
    
    return save_audio_buffer(ctx, buffer, filename, samplerate)

def record_voice_ptt(ctx, input_device_name, config, filename="input.wav"):
    print("Recording (PTT)...", flush=True)
    time.sleep(0.15)  # ver comentario en record_voice_adaptive
    samplerate = choose_input_samplerate(input_device_name, config.get("input_sample_rate"))

    buffer = []
    def callback(indata, frames, time_info, status): buffer.append(indata.copy())
    
    try:
        # Explicitly close stream if it exists to free hardware
        # This is critical on Pi 5 where hardware contention causes freezes
        sd.stop() 
        time.sleep(0.05)  # bajado de 0.2s -- ver comentario en record_voice_adaptive
        
        with sd.InputStream(samplerate=samplerate, channels=1, callback=callback, device=input_device_name):
            while ctx.recording_active.is_set(): 
                if ctx.exiting:
                    break
                sd.sleep(50)
    except Exception as e: 
        print(f"[AUDIO ERROR] PTT Recording Failed: {e}", flush=True)
        return None
        
    return save_audio_buffer(ctx, buffer, filename, samplerate)

def save_audio_buffer(ctx, buffer, filename, samplerate=16000):
    if not buffer: return None
    audio_data = np.concatenate(buffer, axis=0).flatten()
    audio_data = np.nan_to_num(audio_data, nan=0.0, posinf=0.0, neginf=0.0)
    audio_data = (audio_data * 32767).astype(np.int16)
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(audio_data.tobytes())
    ctx.play_sound(ctx.get_random_sound(ACK_SOUNDS_DIR))
    return filename

