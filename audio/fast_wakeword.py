"""Detección de wake word optimizada: caché de sample rate, protección stdin EOF y tolerancia a micro-glitches de PortAudio.

Hay dos caminos: el original (abre su propio stream con `_listen_loop`) y el del bus de audio
(`detect_wake_word_or_ptt_bus`), que recibe frames de 512 muestras de `audio.bus.AudioBus` y los
pasa por `WakeWordFeeder`.
"""
import queue
import select
import sys
from collections import deque

import numpy as np
import sounddevice as sd

from audio.fast_recorder import choose_input_samplerate_cached
from audio.wakeword_head import guardar_activacion
from core.state import BotStates
from core.turnos import pico

WAKE_CHUNK = 1280  # 80 ms a 16 kHz, tamaño que espera openWakeWord


def _puntaje_supera(oww_model, chunk_int16, threshold, vol=None):
    """Alimenta el modelo con un fragmento y dice si algún modelo supera el umbral."""
    oww_model.predict(chunk_int16)
    for mdl in oww_model.prediction_buffer.keys():
        score = list(oww_model.prediction_buffer[mdl])[-1]
        if score > 0.1 and vol is not None:
            print(f"\r[Oww] Score: {score:.3f} | Vol: {vol}   ", end="", flush=True)
        if score > threshold:
            return True
    return False


def _ultimo_puntaje(oww_model):
    """Devuelve (modelo, puntaje) del último valor de cada modelo, para mensajes y guardado."""
    return [(mdl, list(oww_model.prediction_buffer[mdl])[-1]) for mdl in oww_model.prediction_buffer.keys()]


class WakeWordFeeder:
    """Acumula frames del bus en fragmentos de 1280 y les pasa el modelo cuando toca.

    Con modelo normal solo se consulta si el fragmento tiene volumen (> 200); la cabeza personal
    (`sin_compuerta = True`) recibe todos los fragmentos.

    `pico_min` (0 = apagado): ignora el disparo si en los últimos 2 s el pico no llega a ese
    nivel. La cabeza reconoce «bmo» sin importar el volumen, así que también dispara con voces
    lejanas (TV, otra habitación) cuyo turno luego no se entiende. Los positivos de
    entrenamiento tienen pico ≥ 0,071; las activaciones lejanas, 0,008–0,07.
    """

    VENTANA_PICO = 25  # fragmentos de 80 ms = 2 s, lo mismo que se guarda por activación

    def __init__(self, oww_model, threshold, pico_min=0.0):
        self.oww_model = oww_model
        self.threshold = threshold
        self.pico_min = float(pico_min or 0.0)
        self.ultimo_puntaje = 0.0
        self.ultimo_pico = 0.0
        self._acumulador = np.zeros(0, dtype=np.int16)
        self._picos = deque(maxlen=self.VENTANA_PICO)

    def feed(self, frame):
        muestras = np.clip(np.asarray(frame, np.float32) * 32767, -32768, 32767).astype(np.int16)
        self._acumulador = np.concatenate([self._acumulador, muestras])
        while len(self._acumulador) >= WAKE_CHUNK:
            chunk = self._acumulador[:WAKE_CHUNK]
            self._acumulador = self._acumulador[WAKE_CHUNK:]
            vol = int(np.max(np.abs(chunk)))
            self._picos.append(pico(chunk) / 32767.0)
            if vol > 200 or getattr(self.oww_model, "sin_compuerta", False):
                if _puntaje_supera(self.oww_model, chunk, self.threshold, vol):
                    self.ultimo_puntaje = max(p for _, p in _ultimo_puntaje(self.oww_model))
                    self.ultimo_pico = max(self._picos)
                    self.oww_model.reset()
                    self._acumulador = np.zeros(0, dtype=np.int16)
                    if self.ultimo_pico < self.pico_min:
                        print(f"\n[WAKE] Ignorada (puntaje {self.ultimo_puntaje:.2f}): muy baja, pico "
                              f"{self.ultimo_pico:.3f} < {self.pico_min:.3f} (¿voz lejana o TV?).", flush=True)
                        return False
                    return True
        return False

    def reset(self):
        self._acumulador = np.zeros(0, dtype=np.int16)
        self._picos.clear()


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


def detect_wake_word_or_ptt_bus(ctx, bus, feeder, carpeta_activaciones=""):
    """Como `detect_wake_word_or_ptt`, pero escucha frames del `AudioBus` compartido.

    Devuelve "WAKE", "PTT", "CLI" o "EXIT".
    """
    ctx.set_state(BotStates.IDLE, "Esperando...")
    ctx.ptt_event.clear()

    if ctx.oww_model:
        ctx.oww_model.reset()

    if ctx.oww_model is None:
        ctx.ptt_event.wait()
        ctx.ptt_event.clear()
        return "PTT"

    feeder.reset()
    stdin_is_tty = _stdin_es_tty()
    q = bus.subscribe(preroll_s=0)
    try:
        while True:
            if ctx.exiting:
                return "EXIT"
            if ctx.ptt_event.is_set():
                ctx.ptt_event.clear()
                return "PTT"
            if stdin_is_tty:
                rlist, _, _ = select.select([sys.stdin], [], [], 0.001)
                if rlist:
                    sys.stdin.readline()
                    return "CLI"
            try:
                frame = q.get(timeout=0.1)
            except queue.Empty:
                continue
            if feeder.feed(frame):
                print(f"\n[WAKE] Triggered with score: {feeder.ultimo_puntaje:.2f}", flush=True)
                if carpeta_activaciones:
                    try:
                        ruta = guardar_activacion(ctx.oww_model, carpeta_activaciones, feeder.ultimo_puntaje)
                        if ruta:
                            print(f"[WAKE] Activación guardada en {ruta}", flush=True)
                    except Exception as e:
                        print(f"[WAKE] No se pudo guardar la activación: {e}", flush=True)
                return "WAKE"
    finally:
        bus.unsubscribe(q)


def _stdin_es_tty():
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False


def _listen_loop(ctx, stream_args, input_chunk_size, target_chunk_size, use_resampling, wake_threshold,
                 carpeta_activaciones=""):
    stdin_is_tty = _stdin_es_tty()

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
                if _puntaje_supera(ctx.oww_model, audio_data, wake_threshold, current_max):
                    mdl, score = max(_ultimo_puntaje(ctx.oww_model), key=lambda t: t[1])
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
