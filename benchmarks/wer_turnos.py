#!/usr/bin/env python3
"""WER sobre TUS turnos corregidos (benchmarks/revisar_turnos.py) y los errores que se repiten.

    ./venv/bin/python benchmarks/wer_turnos.py                      # WER global y por motor
    ./venv/bin/python benchmarks/wer_turnos.py --reprocesar-whisper # vuelve a transcribir con whisper
    ./venv/bin/python benchmarks/wer_turnos.py --reprocesar-nemotron
"""
import argparse
import collections
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from benchmarks.metricas import calcular_wer  # noqa: E402
from core.alucinaciones import normalizar  # noqa: E402


def sustituciones(ref, hyp):
    """Pares (oído, correcto) de las palabras sustituidas, alineando por Levenshtein sobre palabras."""
    r = normalizar(ref).split()
    h = normalizar(hyp).split()
    n, m = len(r), len(h)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            costo = 0 if r[i - 1] == h[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + costo)
    pares, i, j = [], n, m
    while i > 0 and j > 0:
        costo = 0 if r[i - 1] == h[j - 1] else 1
        if d[i][j] == d[i - 1][j - 1] + costo:
            if costo:
                pares.append((h[j - 1], r[i - 1]))
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return list(reversed(pares))


def main():
    ap = argparse.ArgumentParser(description="WER y errores frecuentes sobre tus turnos corregidos.")
    ap.add_argument("--carpeta", default=str(RAIZ / "benchmarks/turnos"))
    grupo = ap.add_mutually_exclusive_group()
    grupo.add_argument("--reprocesar-whisper", action="store_true")
    grupo.add_argument("--reprocesar-nemotron", action="store_true")
    args = ap.parse_args()

    from benchmarks.revisar_turnos import leer_turnos
    turnos = [t for t in leer_turnos(Path(args.carpeta) / "turnos.jsonl")
              if "correcto" in t and not t.get("descartar")]
    if not turnos:
        sys.exit("No hay turnos corregidos todavía (benchmarks/revisar_turnos.py).")

    hyps = [t.get("texto", "") for t in turnos]
    if args.reprocesar_whisper or args.reprocesar_nemotron:
        hyps = reprocesar(turnos, Path(args.carpeta), nemotron=args.reprocesar_nemotron)

    refs = [t["correcto"] for t in turnos]
    print(f"Turnos corregidos: {len(turnos)}")
    print(f"WER global: {100 * sum(calcular_wer(r, h) for r, h in zip(refs, hyps)) / len(refs):.1f} %")
    por_motor = collections.defaultdict(list)
    for t, r, h in zip(turnos, refs, hyps):
        por_motor[t.get("motor", "?")].append((r, h))
    for motor, pares in sorted(por_motor.items()):
        w = 100 * sum(calcular_wer(r, h) for r, h in pares) / len(pares)
        print(f"  {motor}: {w:.1f} % ({len(pares)} turnos)")

    cuenta = collections.Counter()
    for r, h in zip(refs, hyps):
        cuenta.update(sustituciones(r, h))
    print("\nSustituciones más frecuentes (oído → correcto):")
    for (oido, correcto), n in cuenta.most_common(20):
        print(f"  {n:3d}  «{oido}» → «{correcto}»")


def reprocesar(turnos, carpeta, nemotron):
    """Transcribe de nuevo los WAV con un motor (para comparar motores o prompts)."""
    from core.config import load_config
    CURRENT_CONFIG = load_config()
    if nemotron:
        from audio.stt_nemotron import NemotronSTT
        motor = NemotronSTT(CURRENT_CONFIG["nemotron_dir"], idioma=CURRENT_CONFIG.get("nemotron_idioma") or None)
    else:
        from audio.stt_whisper import WhisperSTT
        motor = WhisperSTT(CURRENT_CONFIG)
    return [motor.transcribe(str(carpeta / t["archivo"])) or "" for t in turnos]


if __name__ == "__main__":
    main()
