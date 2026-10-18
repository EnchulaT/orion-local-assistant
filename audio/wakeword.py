"""Detección de wake word (openWakeWord) y bucle de escucha con fallback a PTT.

Las funciones aquí reciben `ctx` (la instancia de BotGUI) para leer/escribir
el estado compartido (oww_model, ptt_event, exiting, set_state), siguiendo
el mismo patrón ya usado por tools.execute_tool(tool_name, args, context=self).
"""
import sys
import select
import numpy as np
import sounddevice as sd

from core.state import BotStates
from audio.device_utils import choose_input_samplerate


def detect_wake_word_or_ptt(ctx, input_device_name, config, wake_threshold):
    ctx.set_state(BotStates.IDLE, "Esperando...")
    ctx.ptt_event.clear()
    
    if ctx.oww_model: ctx.oww_model.reset()

    if ctx.oww_model is None:
        ctx.ptt_event.wait()
        ctx.ptt_event.clear()
        return "PTT"

    CHUNK_SIZE = 1280
    OWW_SAMPLE_RATE = 16000

    input_rate = choose_input_samplerate(input_device_name, config.get("input_sample_rate"))
    use_resampling = (input_rate != OWW_SAMPLE_RATE)
    input_chunk_size = int(CHUNK_SIZE * (input_rate / OWW_SAMPLE_RATE)) if use_resampling else CHUNK_SIZE

    stream_args = {
        "samplerate": input_rate, 
        "channels": 1, 
        "dtype": 'int16', 
        "blocksize": input_chunk_size, 
        "device": input_device_name
    }

    # Try to find a compatible block size and sample rate
    try:
        # First attempt: standard settings
        _listen_loop(ctx, stream_args, input_chunk_size, CHUNK_SIZE, use_resampling, wake_threshold)
    except StopIteration as si:
        return str(si)
    except Exception as e:
        print(f"[AUDIO] Stream failed with defaults: {e}. Retrying with loose settings...", flush=True)
        try:
            # Second attempt: Let PortAudio decide blocksize (0) and latency
            stream_args["blocksize"] = 0 
            stream_args["latency"] = "high"
            # If blocksize is variable, we must read specific amounts manually or handle buffering.
            # Simplest fallback: Just attempt small fixed block
            stream_args["blocksize"] = 1024
            use_resampling = True
            
            _listen_loop(ctx, stream_args, 1024, CHUNK_SIZE, use_resampling, wake_threshold)
        except StopIteration as si:
            return str(si)
        except Exception as e2:
            print(f"[CRITICAL] Wake Word Stream Error: {e2}")
            ctx.ptt_event.wait()
            return "PTT"
    
    return "WAKE"

def _listen_loop(ctx, stream_args, input_chunk_size, target_chunk_size, use_resampling, wake_threshold):
    # Force software backend (no mmap) via environment variable if possible, 
    # but here we can try to hint loop settings.
    # However, the most effective fix for ALSA mmap issues is often just asking for 'blocksize=0' 
    # and letting portaudio manage the buffering, OR very small chunks.
    
    # Let's try to be less aggressive with reads.

    with sd.InputStream(**stream_args) as stream:
            print(f"[AUDIO] Listening with rate {stream_args['samplerate']} and block {stream_args['blocksize']}", flush=True)
            
            # Pre-allocate buffer for speed
            # If blocksize is 0, we read what is available.
            
            while True:
                if ctx.exiting:
                    raise StopIteration("EXIT")

                if ctx.ptt_event.is_set():
                    ctx.ptt_event.clear()
                    raise StopIteration("PTT")

                rlist, _, _ = select.select([sys.stdin], [], [], 0.001)
                if rlist: 
                    sys.stdin.readline()
                    raise StopIteration("CLI")

                # If fallback mode (blocksize 0), read fixed amount
                read_size = input_chunk_size
                if stream_args.get('blocksize') == 0:
                    read_size = 1024 # Safe small read
                
                try:
                    data, overflow = stream.read(read_size)
                    if overflow:
                        print("!", end="", flush=True) 
                        # If we overflow excessively, raise error to trigger fallback to SAFE MODE (PulseAudio/Software)
                        # We can use a simple counter attached to the function or object, but here raising immediately 
                        # after a few in a row is safest.
                        raise RuntimeError("Audio Buffer Overflow - Triggering Safe Mode")
                except Exception as e:
                    # Convert uncatchable PaErrorCode wrapper to standard Exception if needed
                    # But honestly, `raise e` should work... unless it's a SystemExit?
                    # Let's wrap it in a new exception to be sure it bubbles up
                    raise RuntimeError(f"Audio read failed: {e}")

                audio_data = np.frombuffer(data, dtype=np.int16)

                # Ensure flattening for openwakeword compatibility
                if audio_data.ndim > 1:
                    audio_data = audio_data.flatten()

                if use_resampling:
                    # FAST RESAMPLING: Nearest-neighbor slicing instead of scipy.signal.resample
                    # This avoids the CPU bottleneck that causes overflow (!!!!!!!) on Raspberry Pi
                    step = len(audio_data) / target_chunk_size
                    indices = np.arange(0, len(audio_data), step)[:target_chunk_size].astype(int)
                    audio_data = audio_data[indices]
                
                # Convert to float for model prediction without needing heavy resampling logic
                # The wake word model needs 16000, which we just faked above.
                
                # Debug volume occasionally
                current_max = np.max(np.abs(audio_data))
                
                # Only predict if volume is significant to save CPU
                if current_max > 200: 
                    prediction = ctx.oww_model.predict(audio_data)
                    for mdl in ctx.oww_model.prediction_buffer.keys():
                        score = list(ctx.oww_model.prediction_buffer[mdl])[-1]
                        if score > 0.1: # Show potential triggers
                            print(f"\r[Oww] Score: {score:.3f} | Vol: {current_max}   ", end="", flush=True)

                        if score > wake_threshold:
                            print(f"\n[WAKE] Triggered on '{mdl}' with score: {score:.2f}", flush=True)
                            ctx.oww_model.reset() 
                            return # Success
