"""Grabación optimizada: caché de sample rate, VAD con detección de inicio de voz, recorte de silencio, downsample a 16kHz y ACK asíncrono."""
import math
import queue
import time
import wave

import numpy as np
import scipy.signal
import sounddevice as sd

from audio.device_utils import choose_input_samplerate
from audio.endpointing import ESPERANDO, FIN, FRAME_S, SIN_VOZ
from audio.fast_tts import play_sound_async
from core.latency import marcar
from core.timing import step_timer

ACK_SOUNDS_DIR = "sounds/ack_sounds"
WHISPER_TARGET_RATE = 16000
_SAMPLERATE_CACHE = {}


def choose_input_samplerate_cached(device, preferred=None):
    key = (device, preferred)
    if key not in _SAMPLERATE_CACHE:
        _SAMPLERATE_CACHE[key] = choose_input_samplerate(device, preferred)
    return _SAMPLERATE_CACHE[key]


def _downsample_to_16k(audio_float, samplerate):
    if samplerate == WHISPER_TARGET_RATE or len(audio_float) == 0:
        return audio_float, samplerate
    g = math.gcd(int(samplerate), WHISPER_TARGET_RATE)
    up = WHISPER_TARGET_RATE // g
    down = int(samplerate) // g
    resampled = scipy.signal.resample_poly(audio_float.astype(np.float32), up, down)
    return np.clip(resampled, -1.0, 1.0), WHISPER_TARGET_RATE


def record_voice_adaptive(
    ctx,
    input_device_name,
    config,
    filename="input.wav",
    no_speech_timeout=None,
):
    print("Recording (Adaptive)...", flush=True)
    samplerate = choose_input_samplerate_cached(input_device_name, config.get("input_sample_rate"))

    configured_threshold = float(config.get("silence_threshold", 0.0006))
    silence_duration = float(config.get("silence_duration", 0.7))
    max_record_time = float(config.get("max_record_time", 15.0))
    calibration_seconds = float(config.get("noise_calibration_seconds", 0.25))
    if no_speech_timeout is None:
        no_speech_timeout = float(config.get("no_speech_timeout", 4.5))

    chunk_duration = 0.05
    chunk_size = int(samplerate * chunk_duration)
    num_silent_chunks = max(1, int(silence_duration / chunk_duration))
    max_chunks = max(1, int(max_record_time / chunk_duration))
    num_calibration_chunks = max(1, int(calibration_seconds / chunk_duration))
    max_no_speech_chunks = max(1, int(no_speech_timeout / chunk_duration))

    buffer = []
    calibration_levels = []
    recorded_chunks = 0
    silent_chunks = 0
    speech_chunks = 0
    speech_detected = False
    first_speech_idx = None
    last_speech_idx = None
    stop_recording = False
    fin_por_silencio = False

    effective_threshold = configured_threshold
    speech_threshold = configured_threshold * 1.4

    def callback(indata, frames, time_info, status):
        nonlocal silent_chunks, recorded_chunks, speech_chunks, speech_detected
        nonlocal first_speech_idx, last_speech_idx, stop_recording, fin_por_silencio
        nonlocal effective_threshold, speech_threshold

        volume_norm = float(np.linalg.norm(indata) / np.sqrt(len(indata))) if len(indata) else 0.0
        idx = len(buffer)
        buffer.append(indata.copy())
        recorded_chunks += 1

        if recorded_chunks <= num_calibration_chunks:
            calibration_levels.append(volume_norm)
            return
        if recorded_chunks == num_calibration_chunks + 1:
            noise_floor = float(np.mean(calibration_levels)) if calibration_levels else 0.0
            effective_threshold = max(configured_threshold, noise_floor * 2.0)
            speech_threshold = max(configured_threshold * 1.4, noise_floor * 2.4)

        if not speech_detected:
            if volume_norm >= speech_threshold:
                if first_speech_idx is None:
                    first_speech_idx = idx
                last_speech_idx = idx
                speech_chunks += 1
                if speech_chunks >= 2:
                    speech_detected = True
                    silent_chunks = 0
            else:
                speech_chunks = 0
                first_speech_idx = None
                if (recorded_chunks - num_calibration_chunks) >= max_no_speech_chunks:
                    stop_recording = True
            return

        if volume_norm >= effective_threshold:
            last_speech_idx = idx
            silent_chunks = 0
        else:
            silent_chunks += 1
            if silent_chunks >= num_silent_chunks:
                stop_recording = True
                fin_por_silencio = True

    try:
        with step_timer("Grabación (adaptativa)"):
            sd.stop()
            time.sleep(0.02)

            with sd.InputStream(
                samplerate=samplerate,
                channels=1,
                callback=callback,
                device=input_device_name,
                blocksize=chunk_size,
            ):
                while not stop_recording and recorded_chunks < max_chunks:
                    if ctx.exiting:
                        break
                    sd.sleep(int(chunk_duration * 1000))
    except Exception as e:
        print(f"[AUDIO ERROR] Adaptive Recording Failed: {e}", flush=True)
        return None

    if fin_por_silencio:
        ahora = time.monotonic()
        marcar(ctx, "fin_habla", t=ahora - silence_duration)
        marcar(ctx, "fin_turno", t=ahora)

    if not speech_detected or first_speech_idx is None or last_speech_idx is None:
        print("[AUDIO] No se detectó voz; omitiendo transcripción.", flush=True)
        niveles = [float(np.linalg.norm(b) / np.sqrt(len(b))) for b in buffer if len(b)]
        if len(niveles) > num_calibration_chunks:
            print(
                f"[AUDIO] Diagnóstico: piso de ruido={np.mean(niveles[:num_calibration_chunks]):.5f}, "
                f"umbral de voz={speech_threshold:.5f}, "
                f"nivel máximo={max(niveles[num_calibration_chunks:]):.5f}",
                flush=True,
            )
        return None

    pre_pad = int(0.25 / chunk_duration)
    post_pad = int(0.20 / chunk_duration)
    start_idx = max(0, first_speech_idx - pre_pad)
    end_idx = min(len(buffer), last_speech_idx + post_pad + 1)
    trimmed_buffer = buffer[start_idx:end_idx]

    return save_audio_buffer(ctx, trimmed_buffer, filename, samplerate)


def record_voice_ptt(ctx, input_device_name, config, filename="input.wav"):
    print("Recording (PTT)...", flush=True)
    samplerate = choose_input_samplerate_cached(input_device_name, config.get("input_sample_rate"))

    buffer = []

    def callback(indata, frames, time_info, status):
        buffer.append(indata.copy())

    try:
        sd.stop()
        time.sleep(0.02)

        with sd.InputStream(samplerate=samplerate, channels=1, callback=callback, device=input_device_name):
            while ctx.recording_active.is_set():
                if ctx.exiting:
                    break
                sd.sleep(40)
    except Exception as e:
        print(f"[AUDIO ERROR] PTT Recording Failed: {e}", flush=True)
        return None

    marcar(ctx, "fin_habla")
    marcar(ctx, "fin_turno")
    return save_audio_buffer(ctx, buffer, filename, samplerate)


def save_audio_buffer(ctx, buffer, filename, samplerate=16000):
    if not buffer:
        return None
    audio_data = np.concatenate(buffer, axis=0).flatten()
    audio_data = np.nan_to_num(audio_data, nan=0.0, posinf=0.0, neginf=0.0)
    audio_data, out_rate = _downsample_to_16k(audio_data, samplerate)
    pcm16 = np.clip(audio_data * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(out_rate)
        wf.writeframes(pcm16.tobytes())
    play_sound_async(ctx, ctx.get_random_sound(ACK_SOUNDS_DIR))
    return filename


def record_from_bus(ctx, bus, endpointer, config, filename="input.wav", preroll_s=0.3, oyente=None,
                    oyente_margen_frames=20):
    """Graba desde el `AudioBus` hasta el fin de turno que decida `endpointer`.

    `oyente` (opcional, p. ej. `stt_nemotron.TranscriptorEnVivo`) recibe los frames con
    `alimentar(frame)` para transcribir mientras se graba. Empieza a recibirlos cuando el
    endpointer confirma la voz, desde `oyente_margen_frames` antes de la primera voz: con audio
    previo (silencio o ruido), Nemotron se equivoca el doble (ver stt_corpus.md).

    Corta en FIN (silencio tras la voz), SIN_VOZ, `ctx.exiting` o `max_record_time`.
    Devuelve la ruta del WAV, o None si no hubo voz.
    """
    max_frames = max(1, int(float(config.get("max_record_time", 15.0)) / FRAME_S))
    frames = []
    estado = None
    alimentado = False  # ¿el oyente ya está recibiendo frames?
    q = bus.subscribe(preroll_s=preroll_s)
    try:
        with step_timer("Grabación (bus)"):
            while not ctx.exiting and len(frames) < max_frames:
                try:
                    frame = q.get(timeout=0.1)
                except queue.Empty:
                    continue
                frames.append(frame)
                estado = endpointer.feed(frame)
                if oyente is not None:
                    if alimentado:
                        oyente.alimentar(frame)
                    elif estado not in (ESPERANDO, SIN_VOZ) and endpointer.primer_voz is not None:
                        alimentado = True
                        for previo in frames[max(0, endpointer.primer_voz - oyente_margen_frames):]:
                            oyente.alimentar(previo)
                if estado in (FIN, SIN_VOZ):
                    break
    finally:
        bus.unsubscribe(q)

    if estado == FIN:
        ahora = time.monotonic()
        marcar(ctx, "fin_habla", t=ahora - (len(frames) - 1 - endpointer.ultima_voz) * FRAME_S)
        marcar(ctx, "fin_turno")

    if endpointer.primer_voz is None or endpointer.ultima_voz is None:
        print("[AUDIO] No se detectó voz; omitiendo transcripción.", flush=True)
        return None

    # Recorta con 8 frames (256 ms) de margen antes de la voz y 6 (192 ms) después.
    ini = max(0, endpointer.primer_voz - 8)
    fin = min(len(frames), endpointer.ultima_voz + 7)
    audio = np.concatenate(frames[ini:fin]).reshape(-1, 1).astype(np.float32)
    return save_audio_buffer(ctx, [audio], filename, 16000)


def record_voice_ptt_bus(ctx, bus, filename="input.wav"):
    """PTT desde el `AudioBus`: junta frames mientras `ctx.recording_active` esté activo."""
    frames = []
    q = bus.subscribe(preroll_s=0.3)
    try:
        with step_timer("Grabación PTT (bus)"):
            while ctx.recording_active.is_set() and not ctx.exiting:
                try:
                    frames.append(q.get(timeout=0.05))
                except queue.Empty:
                    pass
            while True:  # vacía lo que quedó en la cola al soltar la tecla
                try:
                    frames.append(q.get_nowait())
                except queue.Empty:
                    break
    finally:
        bus.unsubscribe(q)

    marcar(ctx, "fin_habla")
    marcar(ctx, "fin_turno")
    if not frames:
        return None
    audio = np.concatenate(frames).reshape(-1, 1).astype(np.float32)
    return save_audio_buffer(ctx, [audio], filename, 16000)
