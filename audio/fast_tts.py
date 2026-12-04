"""Motor TTS optimizado (Piper persistente + resampleo sin clicks + normalización para voz)."""
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave

import numpy as np
import scipy.signal
import sounddevice as sd

from core.latency import marcar
from core.timing import step_timer

_PIPER_LOCK = threading.Lock()
_PIPER_PROC = None
_PIPER_MODEL = None
_PIPER_TMPDIR = None

# Piper como librería (paquete piper-tts, proyecto piper1-gpl): corre dentro del proceso, sin
# subproceso ni archivos temporales, y lee las voces nuevas (fonemas de varios caracteres) que el
# binario 1.2.0 de piper/ no soporta. Si no está instalada, se usa el binario como antes.
try:
    from piper import PiperVoice as _PiperVoice, SynthesisConfig as _SynthesisConfig
except Exception:
    _PiperVoice = None
_VOCES_LIB = {}

_MODEL_RATE_CACHE = {}
# Frases pre-sintetizadas: clave_cache(texto) -> (audio_int16, sample_rate).
_AUDIO_CACHE = {}
# Por dispositivo de salida (None = el por defecto): {"native_rate": int, "supported": {tasa: bool}}.
_OUTPUT_CFG_CACHE = {}

_URL_RE = re.compile(r"https?://\S+")
_MARKDOWN_RE = re.compile(r"[`*_~#]+")
_BULLET_RE = re.compile(r"(?m)^\s*[-*•]\s+")


def normalize_for_speech(text):
    """Limpia markdown/URLs y expande símbolos comunes para que Piper los lea natural."""
    if not text:
        return ""
    s = _URL_RE.sub("", text)
    s = _BULLET_RE.sub("", s)
    s = _MARKDOWN_RE.sub("", s)
    s = re.sub(r"(\d)\s*%", r"\1 por ciento", s)
    s = s.replace("%", " por ciento")
    s = re.sub(r"°\s*[cC]\b", " grados", s)
    s = re.sub(r"°\s*[fF]\b", " grados Fahrenheit", s)
    s = s.replace("°", " grados")
    s = s.replace("&", " y ")
    s = re.sub(r"[^\w\s,.;:!?-]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _get_model_sample_rate(voice_model):
    if voice_model in _MODEL_RATE_CACHE:
        return _MODEL_RATE_CACHE[voice_model]
    rate = 22050
    cfg_path = f"{voice_model}.json"
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            rate = int(data.get("audio", {}).get("sample_rate", 22050))
        except Exception:
            pass
    _MODEL_RATE_CACHE[voice_model] = rate
    return rate


def dispositivo_salida(ctx_o_config):
    """`output_device` de la configuración (None = salida por defecto). Acepta la GUI o el dict."""
    config = ctx_o_config if isinstance(ctx_o_config, dict) else (getattr(ctx_o_config, "config", None) or {})
    return config.get("output_device")


def _get_output_rate_for(source_rate, device=None):
    """Devuelve (playback_rate, needs_resample) cacheando la consulta a PortAudio por dispositivo."""
    cfg = _OUTPUT_CFG_CACHE.get(device)
    if cfg is None:
        try:
            info = sd.query_devices(kind="output") if device is None else sd.query_devices(device)
            native_rate = int(info["default_samplerate"])
        except Exception:
            native_rate = 48000
        cfg = _OUTPUT_CFG_CACHE[device] = {"native_rate": native_rate, "supported": {}}

    supported = cfg["supported"]
    if source_rate not in supported:
        try:
            sd.check_output_settings(device=device, samplerate=source_rate)
            supported[source_rate] = True
        except Exception:
            supported[source_rate] = False

    if supported[source_rate]:
        return source_rate, False
    return cfg["native_rate"], (cfg["native_rate"] != source_rate)


def _resample_int16(audio_int16, src_rate, dst_rate):
    if src_rate == dst_rate or len(audio_int16) == 0:
        return audio_int16
    g = math.gcd(int(src_rate), int(dst_rate))
    up = int(dst_rate) // g
    down = int(src_rate) // g
    resampled = scipy.signal.resample_poly(audio_int16.astype(np.float32), up, down)
    return np.clip(np.rint(resampled), -32768, 32767).astype(np.int16)


def _stop_piper_locked():
    global _PIPER_PROC, _PIPER_MODEL, _PIPER_TMPDIR
    if _PIPER_PROC is not None:
        try:
            if _PIPER_PROC.stdin:
                _PIPER_PROC.stdin.close()
        except Exception:
            pass
        try:
            _PIPER_PROC.terminate()
            _PIPER_PROC.wait(timeout=1.5)
        except Exception:
            try:
                _PIPER_PROC.kill()
            except Exception:
                pass
    _PIPER_PROC = None
    _PIPER_MODEL = None
    if _PIPER_TMPDIR and os.path.isdir(_PIPER_TMPDIR):
        shutil.rmtree(_PIPER_TMPDIR, ignore_errors=True)
    _PIPER_TMPDIR = None


def _ensure_piper_locked(voice_model):
    global _PIPER_PROC, _PIPER_MODEL, _PIPER_TMPDIR
    if _PIPER_PROC is not None and _PIPER_PROC.poll() is None and _PIPER_MODEL == voice_model:
        return _PIPER_PROC

    _stop_piper_locked()
    if not os.path.exists("./piper/piper") or not os.path.exists(voice_model):
        return None

    _PIPER_TMPDIR = tempfile.mkdtemp(prefix="bmo_piper_")
    _PIPER_PROC = subprocess.Popen(
        [
            "./piper/piper",
            "--model", voice_model,
            "--json-input",
            "--output_dir", _PIPER_TMPDIR,
            "--quiet",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    _PIPER_MODEL = voice_model
    return _PIPER_PROC


def clave_cache(texto):
    """Clave de la caché de frases: el texto tal como se habla, sin espacios extra ni mayúsculas."""
    return normalize_for_speech(texto).strip().lower()


def precalentar_cache(config):
    """Sintetiza las frases fijas (audio/frases_cache.py) y devuelve cuántas guardó."""
    from audio.frases_cache import FRASES_CACHE
    config = config or {}
    voice_model = config.get("voice_model", "piper/en_GB-semaine-medium.onnx")
    speaker = config.get("voice_speaker")
    guardadas = 0
    for frase in FRASES_CACHE:
        clave = clave_cache(frase)
        if not clave:
            continue
        synth = _synthesize_persistent(voice_model, normalize_for_speech(frase), speaker,
                                       config.get("voice_espeak"))
        if synth is not None and len(synth[0]) > 0:
            _AUDIO_CACHE[clave] = synth
            guardadas += 1
    return guardadas


def warm_up(config):
    """Pre-carga el modelo Piper en memoria durante el warmup."""
    voice_model = (config or {}).get("voice_model", "piper/en_GB-semaine-medium.onnx")
    try:
        with step_timer(f"Warmup TTS (Piper, {os.path.basename(voice_model)})"):
            # Sintetizar algo mínimo fuerza la carga real de ONNX y espeak-ng.
            _synthesize_persistent(voice_model, "Hola.", (config or {}).get("voice_speaker"),
                                   (config or {}).get("voice_espeak"))
            _get_output_rate_for(_get_model_sample_rate(voice_model), dispositivo_salida(config or {}))
    except Exception as e:
        print(f"[TTS] Warmup Piper falló (usará fallback): {e}", flush=True)
        return
    try:
        with step_timer("Warmup caché de frases"):
            n = precalentar_cache(config)
        print(f"[TTS] {n} frases pre-sintetizadas.", flush=True)
    except Exception as e:
        print(f"[TTS] No se pudo pre-sintetizar las frases: {e}", flush=True)


def shutdown():
    """Detiene limpiamente el proceso persistente de Piper y borra temporales."""
    with _PIPER_LOCK:
        _stop_piper_locked()
        _VOCES_LIB.clear()


def _sintetizar_libreria_locked(voice_model, clean_text, speaker, espeak=None):
    """Sintetiza con la librería piper-tts (llamar con _PIPER_LOCK tomado).

    `espeak` fuerza el idioma de los fonemas (ej. "es-419" para que la voz inglesa de BMO lea
    español); None = el que dice el .onnx.json de la voz.
    """
    voz = _VOCES_LIB.get(voice_model)
    if voz is None:
        voz = _VOCES_LIB[voice_model] = _PiperVoice.load(voice_model)
    if espeak and voz.config.espeak_voice != espeak:
        voz.config.espeak_voice = espeak
    chunks = list(voz.synthesize(clean_text, _SynthesisConfig(
        speaker_id=int(speaker) if speaker is not None else None)))
    if not chunks:
        return np.zeros(0, np.int16), int(voz.config.sample_rate)
    return np.concatenate([c.audio_int16_array for c in chunks]), int(chunks[0].sample_rate)


def _synthesize_persistent(voice_model, clean_text, speaker=None, espeak=None):
    """Sintetiza con Piper (librería; si no, el proceso persistente). Devuelve (audio_int16, sr) o None."""
    with _PIPER_LOCK:
        if _PiperVoice is not None and os.path.exists(voice_model):
            try:
                return _sintetizar_libreria_locked(voice_model, clean_text, speaker, espeak)
            except Exception as e:
                print(f"[TTS] Piper (librería) falló ({e}); uso el binario.", flush=True)
        for attempt in range(2):
            proc = _ensure_piper_locked(voice_model)
            if proc is None:
                return None
            try:
                payload = {"text": clean_text}
                if speaker is not None:
                    payload["speaker_id"] = int(speaker)
                proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
                proc.stdin.flush()
                wav_path = proc.stdout.readline().strip()
                if not wav_path or not os.path.exists(wav_path):
                    raise RuntimeError("Piper no devolvió ruta WAV válida")
                try:
                    with wave.open(wav_path, "rb") as wf:
                        sr = wf.getframerate()
                        raw = wf.readframes(wf.getnframes())
                finally:
                    try:
                        os.remove(wav_path)
                    except OSError:
                        pass
                return np.frombuffer(raw, dtype=np.int16), sr
            except Exception as e:
                print(f"[TTS] Reiniciando Piper persistente ({e})", flush=True)
                _stop_piper_locked()
                if attempt == 1:
                    return None
    return None


def _synthesize_oneshot(ctx, voice_model, clean_text, speaker=None):
    """Fallback one-shot con --output-raw si el modo persistente falla."""
    args = ["./piper/piper", "--model", voice_model, "--output-raw", "--quiet"]
    if speaker is not None:
        args += ["--speaker", str(int(speaker))]
    proc = subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    ctx.current_audio_process = proc
    try:
        proc.stdin.write(clean_text.encode("utf-8") + b"\n")
        proc.stdin.close()
        raw = proc.stdout.read()
        proc.wait()
        return np.frombuffer(raw, dtype=np.int16), _get_model_sample_rate(voice_model)
    finally:
        if proc.stdout:
            proc.stdout.close()
        if proc.poll() is None:
            proc.terminate()
        ctx.current_audio_process = None


def wait_for_ack(ctx):
    """Espera a que termine cualquier sonido ACK asíncrono antes de hablar."""
    ack_thread = getattr(ctx, "_ack_thread", None)
    if ack_thread is not None and ack_thread.is_alive():
        ack_thread.join(timeout=2.0)


def aplicar_ganancia(chunk, gain):
    """Escala un chunk int16 por `gain` (ducking). Con ganancia 1.0 devuelve el mismo objeto."""
    if gain == 1.0:
        return chunk
    escalado = np.clip(chunk.astype(np.float32) * gain, -32768, 32767)
    return escalado.astype(np.int16)


def speak(ctx, config, text):
    clean = normalize_for_speech(text)
    if not clean:
        return

    print(f"[PIPER SPEAKING] '{clean}'", flush=True)
    voice_model = config.get("voice_model", "piper/en_GB-semaine-medium.onnx")
    speaker = config.get("voice_speaker")

    try:
        with step_timer("TTS (Piper, síntesis + reproducción)"):
            synth = _AUDIO_CACHE.get(clave_cache(text))
            if synth is None:
                synth = _synthesize_persistent(voice_model, clean, speaker, config.get("voice_espeak"))
            if synth is None:
                synth = _synthesize_oneshot(ctx, voice_model, clean, speaker)
            audio_int16, src_rate = synth
            if len(audio_int16) == 0 or ctx.interrupted.is_set():
                return

            device = dispositivo_salida(config)
            playback_rate, needs_resample = _get_output_rate_for(src_rate, device)
            if needs_resample:
                audio_int16 = _resample_int16(audio_int16, src_rate, playback_rate)

            wait_for_ack(ctx)
            if ctx.interrupted.is_set():
                return

            # Registro de lo que realmente empieza a sonar en este turno (para la memoria).
            if hasattr(ctx, "dicho_en_turno"):
                ctx.dicho_en_turno.append(clean)
            block_samples = 2048
            was_interrupted = False
            with sd.RawOutputStream(
                samplerate=playback_rate,
                channels=1,
                dtype="int16",
                device=device,
                latency="low",
                blocksize=block_samples,
            ) as stream:
                for start in range(0, len(audio_int16), block_samples):
                    if ctx.interrupted.is_set():
                        was_interrupted = True
                        break
                    chunk = aplicar_ganancia(audio_int16[start:start + block_samples],
                                             getattr(ctx, "tts_gain", 1.0))
                    ctx.current_volume = int(np.max(np.abs(chunk))) if len(chunk) else 0
                    marcar(ctx, "tts_primer_audio")
                    stream.write(chunk.tobytes())
                if not was_interrupted:
                    stream.stop()
    except Exception as e:
        print(f"Audio Error: {e}", flush=True)
    finally:
        ctx.current_volume = 0


_EFECTOS_LOCK = threading.Lock()


def play_sound(ctx, file_path):
    if not file_path or not os.path.exists(file_path):
        return
    try:
        with wave.open(file_path, "rb") as wf:
            file_sr = wf.getframerate()
            data = wf.readframes(wf.getnframes())
        audio = np.frombuffer(data, dtype=np.int16)
        if len(audio) == 0:
            return
        device = dispositivo_salida(ctx)
        playback_rate, needs_resample = _get_output_rate_for(file_sr, device)
        if needs_resample:
            audio = _resample_int16(audio, file_sr, playback_rate)
        # Stream propio, no sd.play/sd.wait: esos comparten UN stream global y, con dos efectos a la
        # vez desde hilos distintos (ACK + «pensando»), uno lo cerraba mientras otro lo paraba y
        # PortAudio daba segfault (traza en el log del 2026-12-03). El candado evita que se encimen.
        with _EFECTOS_LOCK:
            with sd.OutputStream(samplerate=playback_rate, channels=1, dtype="int16",
                                 device=device) as stream:
                stream.write(np.ascontiguousarray(audio.reshape(-1, 1)))
                stream.stop()  # espera a que suene el final antes de cerrar
    except Exception:
        pass


def play_sound_async(ctx, file_path):
    """Reproduce un efecto (ej. ACK) en segundo plano para no retrasar el STT."""
    if not file_path or not os.path.exists(file_path):
        return
    t = threading.Thread(target=play_sound, args=(ctx, file_path), daemon=True)
    ctx._ack_thread = t
    t.start()


def wait_for_tts(ctx):
    """Espera a que la cola del TTS se vacíe y termine la frase en curso (o a una interrupción)."""
    while ctx.tts_queue or ctx.tts_active.is_set():
        if ctx.interrupted.is_set():
            break
        time.sleep(0.1)


def sonido_al_azar(directorio):
    """Ruta de un .wav al azar de `directorio` (None si no hay)."""
    if not os.path.isdir(directorio):
        return None
    archivos = [f for f in os.listdir(directorio) if f.endswith(".wav")]
    return os.path.join(directorio, random.choice(archivos)) if archivos else None


def bucle_sonidos_pensando(ctx, directorio="sounds/thinking_sounds"):
    """Suena un efecto de «pensando» cada ~5 s mientras `ctx.thinking_sound_active` esté activa."""
    time.sleep(0.5)
    while ctx.thinking_sound_active.is_set():
        play_sound(ctx, sonido_al_azar(directorio))
        for _ in range(50):
            if not ctx.thinking_sound_active.is_set():
                return
            time.sleep(0.1)
