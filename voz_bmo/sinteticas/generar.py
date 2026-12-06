#!/usr/bin/env python3
"""Genera y filtra el corpus sintético: Qwen3-TTS clonando a BMO dice cada frase de `frases.txt`.

Cada clip se acepta solo si:
  - whisper lo entiende exacto (`wer_examen == 0`),
  - se parece a BMO (huella ≥ `--parecido-min`, 0,72 por defecto),
  - dura entre 0,6 y 1,6 × lo que dura la misma frase en Piper `ep1877` (atrapa cortes y repeticiones:
    Qwen a veces se cuelga y repite).

    ./venv/bin/python voz_bmo/sinteticas/generar.py --n 20                # prueba
    ./venv/bin/python voz_bmo/sinteticas/generar.py --n 1500 --reanudar   # de noche

Salida: voz_bmo/datos/sinteticas/wavs/s_NNNNN.wav (22 050 Hz mono), metadata.csv (`archivo.wav|texto`,
solo aceptadas) y progreso.json (todas, con sus medidas; permite reanudar). Los rechazados quedan en
rechazados/ para oírlos.
"""
import argparse
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.sinteticas import qwen  # noqa: E402

DATOS = RAIZ / "voz_bmo" / "datos" / "sinteticas"
FRASES = Path(__file__).resolve().parent / "frases.txt"
PIPER_REF = RAIZ / "voz_bmo" / "datos" / "kaggle_salida" / "voces" / "bmo-ep1877-mel0.454.onnx"
SR = 22050
DUR_MIN_X, DUR_MAX_X = 0.6, 1.6


class DuracionPiper:
    """Duración que da Piper ep1877 a un texto (sin escribir archivos)."""

    def __init__(self, onnx=PIPER_REF):
        from piper import PiperVoice, SynthesisConfig
        self.voz = PiperVoice.load(str(onnx))
        self.cfg = SynthesisConfig(length_scale=1.15)

    def __call__(self, texto):
        n = sum(len(c.audio_int16_bytes) // 2 for c in self.voz.synthesize(texto, syn_config=self.cfg))
        return n / self.voz.config.sample_rate


def a_22k(origen, destino):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(origen), "-ac", "1", "-ar", str(SR), str(destino)],
                   check=True)


def duracion(ruta):
    with wave.open(str(ruta)) as w:
        return w.getnframes() / w.getframerate()


def motivo_rechazo(wer, parecido, dur, dur_piper, parecido_min):
    if wer > 0:
        return f"WER {wer:.2f}"
    if parecido < parecido_min:
        return f"parecido {parecido:.2f}"
    if not DUR_MIN_X * dur_piper <= dur <= DUR_MAX_X * dur_piper:
        return f"duración {dur:.1f}s vs {dur_piper:.1f}s"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--reanudar", action="store_true", help="saltar las frases ya intentadas")
    ap.add_argument("--ref", type=Path, required=True, help="referencia .wav (≤ 30 s); su texto en .txt al lado")
    ap.add_argument("--modelo", type=Path, default=qwen.MODELO)
    ap.add_argument("--mmproj", type=Path, default=qwen.MMPROJ)
    ap.add_argument("--parecido-min", type=float, default=0.72)
    ap.add_argument("--salida", type=Path, default=DATOS)
    ap.add_argument("--puerto", type=int, default=qwen.PUERTO, help="llama-server propio (otro si corren dos)")
    ap.add_argument("--puerto-whisper", type=int, default=8181)
    args = ap.parse_args()

    from voz_bmo.examen import Juez
    ref_texto = args.ref.with_suffix(".txt").read_text(encoding="utf-8").strip()
    frases = [f for f in FRASES.read_text(encoding="utf-8").splitlines() if f.strip()][:args.n]
    wavs, rech = args.salida / "wavs", args.salida / "rechazados"
    wavs.mkdir(parents=True, exist_ok=True)
    rech.mkdir(exist_ok=True)
    progreso_json = args.salida / "progreso.json"
    progreso = json.loads(progreso_json.read_text(encoding="utf-8")) if args.reanudar and progreso_json.exists() else {}

    import signal
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))   # kill → corre el finally (cierra servidores, guarda)
    servidor = qwen.ServidorQwen(args.modelo, args.mmproj, puerto=args.puerto)
    juez, dur_piper = Juez(puerto=args.puerto_whisper), DuracionPiper()
    t0, hechas = time.time(), 0
    try:
        for i, texto in enumerate(frases, start=1):
            nombre = f"s_{i:05d}.wav"
            if nombre in progreso:
                continue
            crudo = args.salida / "_crudo.wav"
            ok = servidor.tts(texto, crudo, args.ref, ref_texto)
            if not ok:
                progreso[nombre] = {"texto": texto, "ok": False, "motivo": "falló la síntesis"}
                continue
            destino = wavs / nombre
            a_22k(crudo, destino)
            wer, parecido, transcrito = juez.medir(destino, texto)
            dur, dp = duracion(destino), dur_piper(texto)
            motivo = motivo_rechazo(wer, parecido, dur, dp, args.parecido_min)
            if motivo:
                destino.replace(rech / nombre)
            progreso[nombre] = {"texto": texto, "ok": motivo is None, "motivo": motivo, "wer": round(wer, 3),
                                "parecido": round(parecido, 3), "duracion": round(dur, 2),
                                "duracion_piper": round(dp, 2), "transcrito": transcrito}
            hechas += 1
            print(f"{nombre} {'OK ' if motivo is None else 'NO '} {motivo or ''} «{texto}»", flush=True)
            if hechas % 10 == 0:
                progreso_json.write_text(json.dumps(progreso, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"  ... {hechas} en {(time.time() - t0) / 60:.0f} min", flush=True)
    finally:
        progreso_json.write_text(json.dumps(progreso, ensure_ascii=False, indent=1), encoding="utf-8")
        servidor.detener()
        juez.cerrar()
    aceptadas = sorted((k, v) for k, v in progreso.items() if v.get("ok") and (wavs / k).exists())
    (args.salida / "metadata.csv").write_text("".join(f"{k}|{v['texto']}\n" for k, v in aceptadas),
                                              encoding="utf-8")
    minutos = sum(v["duracion"] for _, v in aceptadas) / 60
    print(f"\nAceptadas: {len(aceptadas)} de {len(progreso)} ({minutos:.1f} min) -> {args.salida / 'metadata.csv'}")


if __name__ == "__main__":
    main()
