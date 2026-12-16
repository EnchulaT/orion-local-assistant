"""Grabación del turno desde el bus de audio (fin de turno con el endpointer, preroll, ACK asíncrono)
y utilidades de sample rate que también usan los benchmarks de grabación."""
import io
import math
import queue
import time
import wave

import numpy as np
import scipy.signal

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


def save_audio_buffer(ctx, buffer, filename, samplerate=16000):
    if not buffer:
        return None
    audio_data = np.concatenate(buffer, axis=0).flatten()
    audio_data = np.nan_to_num(audio_data, nan=0.0, posinf=0.0, neginf=0.0)
    audio_data, out_rate = _downsample_to_16k(audio_data, samplerate)
    pcm16 = np.clip(audio_data * 32767.0, -32768, 32767).astype(np.int16)
    destino = io.BytesIO() if filename is None else filename
    with wave.open(destino, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(out_rate)
        wf.writeframes(pcm16.tobytes())
    play_sound_async(ctx, ctx.get_random_sound(ACK_SOUNDS_DIR))
    return destino.getvalue() if filename is None else filename


def record_from_bus(ctx, bus, endpointer, config, filename="input.wav", preroll_s=0.3, oyente=None,
                    oyente_margen_frames=20, parar=None):
    """Graba desde el `AudioBus` hasta el fin de turno que decida `endpointer`.

    `oyente` (opcional, p. ej. `stt_nemotron.TranscriptorEnVivo`) recibe los frames con
    `alimentar(frame)` para transcribir mientras se graba. Empieza a recibirlos cuando el
    endpointer confirma la voz, desde `oyente_margen_frames` antes de la primera voz: con audio
    previo (silencio o ruido), Nemotron se equivoca el doble (ver stt_corpus.md).

    Corta en FIN (silencio tras la voz), SIN_VOZ, `ctx.exiting` o `max_record_time`; y con `parar`
    (threading.Event) puesto, solo si todavía no empezó la voz (no corta a nadie a media frase).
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
                if parar is not None and parar.is_set() and estado in (None, ESPERANDO):
                    break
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
