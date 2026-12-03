"""Evalúa el fin de turno sobre el corpus: energía (actual) frente a Silero VAD + Smart Turn.

Por cada grabación agrega 2 s de silencio y pasa el audio por el endpointer en frames de 512.
La referencia es el último frame con voz según Silero (sobre el audio original, sin el silencio
añadido). Un corte es PREMATURO si el endpointer cierra antes de esa última voz.

Uso:
    ./venv/bin/python benchmarks/benchmark_turn.py
    ./venv/bin/python benchmarks/benchmark_turn.py --min-silence 200 --turn-threshold 0.4
"""
import argparse
import csv
import json
import sys
import wave
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from audio.endpointing import FIN, FRAME_MS, SIN_VOZ, EnergyEndpointer, VadTurnEndpointer  # noqa: E402

FRAME = 512
COLA_SILENCIO = 2 * 16000
CORPUS = RAIZ / "benchmarks" / "corpus"
CONFIG = RAIZ / "config.json"
VAD_MODEL = RAIZ / "models" / "silero_vad.onnx"
TURN_MODEL = RAIZ / "models" / "smart-turn-v3.onnx"


def evaluar_archivo(audio, crear_endpointer, vad_referencia):
    """Devuelve {"fin_frame", "prematuro", "retraso_ms"} para un audio float32 a 16 kHz."""
    audio = np.asarray(audio, np.float32).reshape(-1)
    n_frames = len(audio) // FRAME

    # Referencia: último frame con voz en el audio original.
    if hasattr(vad_referencia, "reset"):
        vad_referencia.reset()
    ultima_voz_real = None
    for i in range(n_frames):
        if vad_referencia.is_speech(audio[i * FRAME:(i + 1) * FRAME]):
            ultima_voz_real = i

    # El endpointer ve el mismo audio seguido de silencio.
    con_cola = np.concatenate([audio, np.zeros(COLA_SILENCIO, np.float32)])
    endpointer = crear_endpointer()
    fin_frame = None
    for i in range(len(con_cola) // FRAME):
        estado = endpointer.feed(con_cola[i * FRAME:(i + 1) * FRAME])
        if estado == FIN:
            fin_frame = i
            break
        if estado == SIN_VOZ:
            break

    if fin_frame is None or ultima_voz_real is None:
        return {"fin_frame": fin_frame, "prematuro": False, "retraso_ms": None}
    return {
        "fin_frame": fin_frame,
        "prematuro": fin_frame < ultima_voz_real,
        "retraso_ms": (fin_frame - ultima_voz_real) * FRAME_MS,
    }


def _leer_wav_16k(ruta):
    import scipy.signal
    with wave.open(str(ruta)) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), np.int16).reshape(-1, ch)[:, 0].astype(np.float32) / 32768
    if sr != 16000:
        x = scipy.signal.resample_poly(x, 16000, sr).astype(np.float32)
    return x


def _config_agente():
    base = {"silence_threshold": 0.0006, "silence_duration": 0.7, "noise_calibration_seconds": 0.25,
            "no_speech_timeout": 4.5, "vad_threshold": 0.5, "vad_min_silence_ms": 250,
            "turn_threshold": 0.5, "turn_max_silence_ms": 1200}
    if CONFIG.exists():
        base.update({k: v for k, v in json.loads(CONFIG.read_text(encoding="utf-8")).items() if k in base})
    return base


def _resumen(filas):
    """Prematuros, y retraso (mediana y p90) sobre todos los cortes y sobre los no prematuros."""
    n = len(filas)
    con_fin = [f for f in filas if f["fin_frame"] is not None]
    prematuros = sum(1 for f in filas if f["prematuro"])
    todos = [f["retraso_ms"] for f in con_fin if f["retraso_ms"] is not None]
    validos = [f["retraso_ms"] for f in con_fin if f["retraso_ms"] is not None and not f["prematuro"]]

    def mediana_p90(valores):
        if not valores:
            return float("nan"), float("nan")
        return float(np.median(valores)), float(np.percentile(valores, 90))

    med_t, p90_t = mediana_p90(todos)
    med_v, p90_v = mediana_p90(validos)
    return {"n": n, "sin_fin": n - len(con_fin), "prematuro_pct": 100.0 * prematuros / max(n, 1),
            "mediana_ms": med_t, "p90_ms": p90_t, "mediana_valido_ms": med_v, "p90_valido_ms": p90_v}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min-silence", type=float, help="vad_min_silence_ms")
    ap.add_argument("--max-silence", type=float, help="turn_max_silence_ms")
    ap.add_argument("--turn-threshold", type=float)
    args = ap.parse_args()

    cfg = _config_agente()
    if args.min_silence is not None:
        cfg["vad_min_silence_ms"] = args.min_silence
    if args.max_silence is not None:
        cfg["turn_max_silence_ms"] = args.max_silence
    if args.turn_threshold is not None:
        cfg["turn_threshold"] = args.turn_threshold

    from audio.turn import SmartTurn
    from audio.vad import SileroVAD
    turno = SmartTurn(str(TURN_MODEL))

    def energia():
        return EnergyEndpointer(cfg, no_speech_timeout=cfg["no_speech_timeout"])

    def vad_turno():
        return VadTurnEndpointer(
            SileroVAD(str(VAD_MODEL), threshold=cfg["vad_threshold"]), turno,
            min_silence_ms=cfg["vad_min_silence_ms"], max_silence_ms=cfg["turn_max_silence_ms"],
            turn_threshold=cfg["turn_threshold"], no_speech_timeout=cfg["no_speech_timeout"])

    with open(CORPUS / "corpus.csv", encoding="utf-8") as f:
        filas_csv = list(csv.DictReader(f))

    resultados = {"energia": [], "vad": []}
    tipos = {}
    for fila in filas_csv:
        audio = _leer_wav_16k(CORPUS / fila["archivo"])
        vad_ref = SileroVAD(str(VAD_MODEL), threshold=cfg["vad_threshold"])
        r_e = evaluar_archivo(audio, energia, vad_ref)
        r_v = evaluar_archivo(audio, vad_turno, vad_ref)
        resultados["energia"].append(r_e)
        resultados["vad"].append(r_v)
        tipos.setdefault(fila["tipo"], {"energia": [], "vad": []})
        tipos[fila["tipo"]]["energia"].append(r_e)
        tipos[fila["tipo"]]["vad"].append(r_v)

    print("# Fin de turno: energía frente a VAD + Smart Turn\n")
    print("Configuración: " + ", ".join(f"{k}={cfg[k]}" for k in
          ("vad_threshold", "vad_min_silence_ms", "turn_threshold", "turn_max_silence_ms")) + "\n")
    print("| tipo | endpointer | n | sin FIN | prematuros | mediana retraso (ms) | p90 retraso (ms) "
          "| mediana sin prematuros (ms) | p90 sin prematuros (ms) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for tipo in sorted(tipos) + ["TOTAL"]:
        grupo = tipos[tipo] if tipo != "TOTAL" else resultados
        for nombre in ("energia", "vad"):
            r = _resumen(grupo[nombre])
            print(f"| {tipo} | {nombre} | {r['n']} | {r['sin_fin']} | {r['prematuro_pct']:.1f} % | "
                  f"{r['mediana_ms']:.0f} | {r['p90_ms']:.0f} | "
                  f"{r['mediana_valido_ms']:.0f} | {r['p90_valido_ms']:.0f} |")


if __name__ == "__main__":
    main()
