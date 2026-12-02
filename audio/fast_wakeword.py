"""Detección de wake word optimizada: caché de sample rate, protección stdin EOF y tolerancia a micro-glitches de PortAudio."""
import select
import sys

import numpy as np
import sounddevice as sd

from audio.fast_recorder import choose_input_samplerate_cached
from audio.wakeword_head import guardar_activacion
from core.state import BotStates


def detect_wake_word_or_ptt(ctx, input_device_name, config, wake_threshold):
    ctx.set_state(BotStates.IDLE, "Esperando...")
    ctx.ptt_event.clear()

    if ctx.oww_model:
        ctx.oww_model.reset()

    if ctx.oww_model is None:
        ctx.ptt_event.wait()
        ctx.ptt_event.clear()
        return "PTT"

    CHUNK_SIZE = 1280
    OWW_SAMPLE_RATE = 16000

    input_rate = choose_input_samplerate_cached(input_device_name, config.get("input_sample_rate"))
    use_resampling = input_rate != OWW_SAMPLE_RATE
    input_chunk_size = int(CHUNK_SIZE * (input_rate / OWW_SAMPLE_RATE)) if use_resampling else CHUNK_SIZE

    stream_args = {
        "samplerate": input_rate,
        "channels": 1,
        "dtype": "int16",
        "blocksize": input_chunk_size,
        "device": input_device_name,
    }
    carpeta_activaciones = config.get("wake_word_save_activations") or ""

    try:
        _listen_loop(ctx, stream_args, input_chunk_size, CHUNK_SIZE, use_resampling, wake_threshold,
                     carpeta_activaciones)
    except StopIteration as si:
        return str(si)
    except Exception as e:
        print(f"[AUDIO] Stream failed with defaults: {e}. Retrying with loose settings...", flush=True)
        try:
            stream_args["latency"] = "high"
            stream_args["blocksize"] = 1024
            _listen_loop(ctx, stream_args, 1024, CHUNK_SIZE, True, wake_threshold, carpeta_activaciones)
        except StopIteration as si:
            return str(si)
        except Exception as e2:
            print(f"[CRITICAL] Wake Word Stream Error: {e2}")
            ctx.ptt_event.wait()
            return "PTT"

    return "WAKE"


def _listen_loop(ctx, stream_args, input_chunk_size, target_chunk_size, use_resampling, wake_threshold,
                 carpeta_activaciones=""):
    stdin_is_tty = False
    try:
        stdin_is_tty = bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        stdin_is_tty = False

    consecutive_overflows = 0

    with sd.InputStream(**stream_args) as stream:
        print(f"[AUDIO] Listening with rate {stream_args['samplerate']} and block {stream_args['blocksize']}", flush=True)

        while True:
            if ctx.exiting:
                raise StopIteration("EXIT")

            if ctx.ptt_event.is_set():
                ctx.ptt_event.clear()
                raise StopIteration("PTT")

            if stdin_is_tty:
                rlist, _, _ = select.select([sys.stdin], [], [], 0.001)
                if rlist:
                    sys.stdin.readline()
                    raise StopIteration("CLI")

            read_size = 1024 if stream_args.get("blocksize") == 0 else input_chunk_size

            try:
                data, overflow = stream.read(read_size)
                if overflow:
                    consecutive_overflows += 1
                    print("!", end="", flush=True)
                    if consecutive_overflows >= 3:
                        raise RuntimeError("Audio Buffer Overflow - Triggering Safe Mode")
                else:
                    consecutive_overflows = 0
            except Exception as e:
                raise RuntimeError(f"Audio read failed: {e}")

            audio_data = np.frombuffer(data, dtype=np.int16)
            if audio_data.ndim > 1:
                audio_data = audio_data.flatten()

            if use_resampling:
                step = len(audio_data) / target_chunk_size
                indices = np.arange(0, len(audio_data), step)[:target_chunk_size].astype(int)
                audio_data = audio_data[indices]

            current_max = np.max(np.abs(audio_data))
            # La cabeza personal necesita TODOS los fragmentos (extractor de streaming);
            # el modelo original solo se consulta si hay algo de volumen.
            if current_max > 200 or getattr(ctx.oww_model, "sin_compuerta", False):
                ctx.oww_model.predict(audio_data)
                for mdl in ctx.oww_model.prediction_buffer.keys():
                    score = list(ctx.oww_model.prediction_buffer[mdl])[-1]
                    if score > 0.1:
                        print(f"\r[Oww] Score: {score:.3f} | Vol: {current_max}   ", end="", flush=True)
                    if score > wake_threshold:
                        print(f"\n[WAKE] Triggered on '{mdl}' with score: {score:.2f}", flush=True)
                        if carpeta_activaciones:
                            try:
                                ruta = guardar_activacion(ctx.oww_model, carpeta_activaciones, score)
                                if ruta:
                                    print(f"[WAKE] Activación guardada en {ruta}", flush=True)
                            except Exception as e:
                                print(f"[WAKE] No se pudo guardar la activación: {e}", flush=True)
                        ctx.oww_model.reset()
                        return
