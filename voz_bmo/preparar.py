#!/usr/bin/env python3
"""Paso 1: corta en frases el audio de BMO y transcribe cada frase.

Entrada: `voz_bmo/datos/limpio/` (la voz ya separada por `separar_voz.py`) si existe; si no,
`voz_bmo/datos/crudo/` (audio que ya viene sin música ni efectos). Cualquier formato que lea ffmpeg.

Salida:
- `voz_bmo/datos/clips/<origen>_NNNN.wav`: cada frase, 22050 Hz mono (lo que usa Piper).
- `voz_bmo/datos/clips16k/`: las mismas frases a 16 kHz (para Whisper).
- `voz_bmo/datos/transcripciones.json`: texto, duración y archivo de origen de cada frase.

Es reanudable: un archivo de `crudo/` que ya tiene frases no se vuelve a procesar. Usa su propio
whisper-server (puerto 8179): no choca con un BMO abierto, pero compiten por la CPU.

Uso:
    ./venv/bin/python voz_bmo/preparar.py
"""
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

DATOS = RAIZ / "voz_bmo" / "datos"
CRUDO = DATOS / "crudo"
LIMPIO = DATOS / "limpio"
CLIPS = DATOS / "clips"
CLIPS16 = DATOS / "clips16k"
TRANSCRIPCIONES = DATOS / "transcripciones.json"

SR_VOZ = 22050          # Piper medium
SR_VAD = 16000          # Silero y Whisper
FRAME = 512             # muestras por frame de Silero (32 ms)
FRAME_S = FRAME / SR_VAD
MARGEN_S = 0.10         # silencio que se deja antes y después de cada frase
# Pista para Whisper con los nombres de la serie, escritos COMO SE PRONUNCIAN en el doblaje latino
# (el texto del entrenamiento debe coincidir con lo que se oye: «Bimo», no «BMO»).
PROMPT_WHISPER = "Hora de aventura. Bimo, Finn, Jake, Marceline, la Dulce Princesa, el Rey Helado."
EXTENSIONES = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm", ".mp4", ".mkv"}


def segmentar(probs, umbral=0.5, min_silencio_s=0.35, min_clip_s=1.0, max_clip_s=12.0):
    """Frases a partir de las probabilidades de voz por frame. Devuelve [(inicio, fin)] en frames.

    - Une regiones de voz separadas por menos de `min_silencio_s` (pausas dentro de la frase).
    - Parte las regiones más largas que `max_clip_s` en su pausa interna más larga (Piper entrena
      mejor con frases de pocos segundos).
    - Descarta las más cortas que `min_clip_s`.
    """
    voz = [p >= umbral for p in probs]
    min_sil = max(1, round(min_silencio_s / FRAME_S))
    regiones, inicio, silencio = [], None, 0
    for i, v in enumerate(voz):
        if v:
            if inicio is None:
                inicio = i
            silencio = 0
        elif inicio is not None:
            silencio += 1
            if silencio >= min_sil:
                regiones.append((inicio, i - silencio + 1))
                inicio, silencio = None, 0
    if inicio is not None:
        regiones.append((inicio, len(voz) - silencio))

    max_frames = round(max_clip_s / FRAME_S)

    def partir(a, b):
        if b - a <= max_frames:
            return [(a, b)]
        # Pausa interna más larga (frames sin voz seguidos); si no hay, el frame menos probable.
        mejor, mejor_len, i = None, 0, a + 1
        while i < b - 1:
            if not voz[i]:
                j = i
                while j < b - 1 and not voz[j]:
                    j += 1
                if j - i > mejor_len:
                    mejor, mejor_len = (i + j) // 2, j - i
                i = j
            else:
                i += 1
        if mejor is None:
            mejor = min(range(a + 1, b - 1), key=lambda k: probs[k])
        return partir(a, mejor) + partir(mejor, b)

    min_frames = round(min_clip_s / FRAME_S)
    return [(a, b) for r in regiones for (a, b) in partir(*r) if b - a >= min_frames]


def leer_audio(ruta, sr):
    """Audio mono float32 a `sr` Hz, con ffmpeg (acepta cualquier formato)."""
    salida = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(ruta), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True, check=True)
    return np.frombuffer(salida.stdout, np.float32)


def guardar_wav(ruta, audio, sr):
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def nombre_seguro(texto):
    return re.sub(r"[^A-Za-z0-9]+", "_", texto).strip("_").lower()[:40] or "audio"


def main():
    import contextlib
    from audio.fast_stt import FastWhisperSTT
    from audio.vad import SileroVAD

    entrada = LIMPIO if any(p.suffix.lower() in EXTENSIONES for p in LIMPIO.glob("*")) else CRUDO
    archivos = sorted(p for p in entrada.glob("*") if p.suffix.lower() in EXTENSIONES)
    if not archivos:
        print(f"No hay audio en {LIMPIO} ni en {CRUDO}.")
        return
    print(f"Leyendo de {entrada.name}/")
    CLIPS.mkdir(parents=True, exist_ok=True)
    CLIPS16.mkdir(parents=True, exist_ok=True)
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8")) if TRANSCRIPCIONES.exists() else {}

    config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    config["whisper_server_port"] = 8179
    with contextlib.redirect_stdout(sys.stderr):
        stt = FastWhisperSTT(config)
        stt.start_server()
    try:
        for archivo in archivos:
            origen = nombre_seguro(archivo.stem)
            if any(v.get("origen") == archivo.name for v in trans.values()):
                print(f"[OK] {archivo.name} ya procesado.")
                continue
            a16, a22 = leer_audio(archivo, SR_VAD), leer_audio(archivo, SR_VOZ)
            vad = SileroVAD(str(RAIZ / "models" / "silero_vad.onnx"))
            probs = [vad.prob(a16[i:i + FRAME]) for i in range(0, len(a16) - FRAME + 1, FRAME)]
            frases = segmentar(probs)
            print(f"[{archivo.name}] {len(a16) / SR_VAD:.0f} s de audio -> {len(frases)} frases")
            for n, (a, b) in enumerate(frases):
                t0 = max(0.0, a * FRAME_S - MARGEN_S)
                t1 = min(len(a16) / SR_VAD, b * FRAME_S + MARGEN_S)
                clip_id = f"{origen}_{n:04d}"
                guardar_wav(CLIPS / f"{clip_id}.wav", a22[int(t0 * SR_VOZ):int(t1 * SR_VOZ)], SR_VOZ)
                ruta16 = CLIPS16 / f"{clip_id}.wav"
                guardar_wav(ruta16, a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], SR_VAD)
                with contextlib.redirect_stdout(sys.stderr):
                    texto = stt.transcribe(str(ruta16), prompt_override=PROMPT_WHISPER) or ""
                trans[clip_id] = {"texto": texto, "duracion": round(t1 - t0, 2), "origen": archivo.name}
                print(f"  {clip_id} ({t1 - t0:.1f} s): {texto}")
            TRANSCRIPCIONES.write_text(json.dumps(trans, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        with contextlib.redirect_stdout(sys.stderr):
            stt.stop_server()

    minutos = sum(v["duracion"] for v in trans.values()) / 60
    print(f"\n{len(trans)} frases, {minutos:.1f} min en total. Siguiente: ./venv/bin/python voz_bmo/revisar.py")


if __name__ == "__main__":
    main()
