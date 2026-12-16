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

from audio.cola_tts import ColaTTS, aplicar_ganancia, con_silencio_final  # noqa: F401 (aplicar_ganancia se reexporta)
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
    # «¿» y «¡» se conservan: marcan la entonación de pregunta/exclamación desde el inicio y Phonon
    # los tiene en su vocabulario (antes se borraban y «¿Qué necesitas?» llegaba como «Qué necesitas?»).
    s = re.sub(r"[^\w\s,.;:!?¿¡-]", "", s)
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


_PHONON_ROTO = False


def _sintetizar(config, clean):
    """(audio_int16, tasa) con el motor de config["tts_motor"]; si Phonon falla, sigue con Piper."""
    global _PHONON_ROTO
    config = config or {}
    if config.get("tts_motor") == "phonon" and not _PHONON_ROTO:
        try:
            from audio import tts_phonon
            return tts_phonon.sintetizar(config, clean)
        except Exception as e:
            _PHONON_ROTO = True     # no reintentar en cada frase (cargarlo puede tardar o pedir red)
            print(f"[TTS] Phonon falló ({e}); uso Piper el resto de la sesión.", flush=True)
    return _synthesize_persistent(config.get("voice_model", "piper/en_GB-semaine-medium.onnx"), clean,
                                  config.get("voice_speaker"), config.get("voice_espeak"))


def _stream_phonon(config, clean):
    """(pedazos int16 a la tasa de salida + silencio final, tasa) con Phonon en streaming: la
    frase empieza a sonar con el primer pedazo (~0,1 s) en vez de esperar a la frase entera.
    None si el motor no es Phonon o falla (entonces se sintetiza entera con Piper)."""
    global _PHONON_ROTO
    if (config or {}).get("tts_motor") != "phonon" or _PHONON_ROTO:
        return None
    try:
        from audio import tts_phonon
        with step_timer("TTS (Phonon, primer pedazo)"):
            pedazos, src_rate = tts_phonon.stream(config, clean)
    except Exception as e:
        _PHONON_ROTO = True
        print(f"[TTS] Phonon falló ({e}); uso Piper el resto de la sesión.", flush=True)
        return None
    playback_rate, needs_resample = _get_output_rate_for(src_rate, dispositivo_salida(config))

    def salida():
        try:
            for pedazo in pedazos:
                yield _resample_int16(pedazo, src_rate, playback_rate) if needs_resample else pedazo
            yield np.zeros(int(playback_rate * SILENCIO_FINAL_MS / 1000), np.int16)
        finally:
            pedazos.close()
    gen = salida()
    return _ConCierre(gen, pedazos), playback_rate


class _ConCierre:
    """Envuelve un generador para que close() también cierre la fuente aunque no haya empezado."""

    def __init__(self, gen, fuente):
        self._gen, self._fuente = gen, fuente

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._gen)

    def close(self):
        self._gen.close()
        self._fuente.close()


def motor(config):
    return "Phonon" if (config or {}).get("tts_motor") == "phonon" else "Piper"


def clave_cache(texto):
    """Clave de la caché de frases: el texto tal como se habla, sin espacios extra ni mayúsculas."""
    return normalize_for_speech(texto).strip().lower()


def precalentar_cache(config):
    """Sintetiza las frases fijas (audio/frases_cache.py) y devuelve cuántas guardó."""
    from audio.frases_cache import FRASES_CACHE
    config = config or {}
    guardadas = 0
    for frase in FRASES_CACHE:
        clave = clave_cache(frase)
        if not clave:
            continue
        synth = _sintetizar(config, normalize_for_speech(frase))
        if synth is not None and len(synth[0]) > 0:
            _AUDIO_CACHE[clave] = synth
            guardadas += 1
    return guardadas


def warm_up(config):
    """Pre-carga el modelo Piper en memoria durante el warmup."""
    voice_model = (config or {}).get("voice_model", "piper/en_GB-semaine-medium.onnx")
    try:
        with step_timer(f"Warmup TTS ({motor(config)}, {os.path.basename(voice_model)})"):
            # Sintetizar algo mínimo fuerza la carga real del modelo (y de espeak-ng en Piper).
            synth = _sintetizar(config, "Hola.")
            tasa = synth[1] if synth else _get_model_sample_rate(voice_model)
            _get_output_rate_for(tasa, dispositivo_salida(config or {}))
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
    from audio import tts_phonon
    tts_phonon.descargar()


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


SILENCIO_FINAL_MS = 200   # colchón tras cada frase: pausa natural y el final no se corta


def sintetizar_frase(ctx, config, text):
    """Texto → (texto_limpio, audio_int16 a la tasa de salida + silencio final, tasa) o None.

    Es la etapa 1 de audio/cola_tts.ColaTTS; la reproducción la hace la etapa 2.
    """
    clean = normalize_for_speech(text)
    if not clean:
        return None
    print(f"[TTS] Síntesis de {len(clean)} caracteres", flush=True)
    voice_model = config.get("voice_model", "piper/en_GB-semaine-medium.onnx")
    speaker = config.get("voice_speaker")
    if clave_cache(text) not in _AUDIO_CACHE:
        en_vivo = _stream_phonon(config, clean)
        if en_vivo is not None:
            return (clean, *en_vivo)
    with step_timer(f"TTS ({motor(config)}, síntesis)"):
        synth = _AUDIO_CACHE.get(clave_cache(text))
        if synth is None:
            synth = _sintetizar(config, clean)
        if synth is None:
            synth = _synthesize_oneshot(ctx, voice_model, clean, speaker)
    audio_int16, src_rate = synth
    if len(audio_int16) == 0:
        return None
    playback_rate, needs_resample = _get_output_rate_for(src_rate, dispositivo_salida(config))
    if needs_resample:
        audio_int16 = _resample_int16(audio_int16, src_rate, playback_rate)
    return clean, con_silencio_final(audio_int16, playback_rate, SILENCIO_FINAL_MS), playback_rate


def abridor_de_salida(config):
    """Función rate -> stream de salida para ColaTTS.

    Latencia «high» (búfer de ~0,1–0,2 s): con «low» cualquier tirón de CPU o del GIL (wake word,
    stream del LLM) vaciaba el búfer y se oía un corte. 100 ms más de latencia no se notan.
    """
    device = dispositivo_salida(config)

    def abrir(rate):
        stream = sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16", device=device,
                                    latency="high")
        stream.start()
        return stream
    return abrir


def nueva_cola(ctx, config):
    """La cola de dos etapas (síntesis → reproducción) del agente, sin arrancar."""
    def sintetizar(texto):
        remota = getattr(ctx, "salida_remota", None)
        if remota is not None:          # turno del celular (remoto/): el texto va allá, no al parlante
            limpio = normalize_for_speech(texto)
            if limpio:
                remota.append(limpio)
            return None
        return sintetizar_frase(ctx, config, texto)
    return ColaTTS(ctx, sintetizar, abridor_de_salida(config))


_EFECTOS_LOCK = threading.Lock()


def play_sound(ctx, file_path):
    if not file_path or not os.path.exists(file_path):
        return
    try:
        with wave.open(file_path, "rb") as wf:
            file_sr = wf.getframerate()
            data = wf.readframes(wf.getnframes())
    except Exception:
        return
    tocar_audio(ctx, np.frombuffer(data, dtype=np.int16), file_sr)


def tocar_audio(ctx, audio, sr):
    """Reproduce un efecto int16 mono y espera a que termine (un stream propio por efecto)."""
    try:
        if len(audio) == 0:
            return
        device = dispositivo_salida(ctx)
        playback_rate, needs_resample = _get_output_rate_for(sr, device)
        if needs_resample:
            audio = _resample_int16(audio, sr, playback_rate)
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


def tocar_ding_dong(ctx):
    """El timbre de los avisos (audio/ding_dong.py), sincrónico: el aviso se dice después."""
    from audio import ding_dong
    tocar_audio(ctx, ding_dong.generar(), ding_dong.SR)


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
