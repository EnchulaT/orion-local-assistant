#!/usr/bin/env python3
"""Compara variantes de Qwen3-TTS (modelo × referencia) con las 40 frases del examen.

    ./venv/bin/python voz_bmo/sinteticas/comparar.py --ref models/tts/ref/a.wav --ref models/tts/ref/b.wav \
        [--modelos q4 q8] [--frases N] [--salida benchmarks/results/tts_sinteticas.md]

Cada variante deja sus muestras en models/voces_prueba/sinteticas_<fecha>/<variante>/NN.wav y una fila
del informe (WER, parecido, segundos de síntesis por segundo de audio).
"""
import argparse
import sys
import time
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.examen import MUESTRAS, Juez, duracion_wav, examinar_carpeta_wav, informe, leer_frases  # noqa: E402
from voz_bmo.sinteticas import qwen  # noqa: E402

MODELOS = {"q4": qwen.MODELO, "q8": qwen.MODELO_Q8}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", type=Path, action="append", required=True, help=".wav con su .txt al lado")
    ap.add_argument("--modelos", nargs="+", default=["q4", "q8"], choices=sorted(MODELOS))
    ap.add_argument("--mmproj", choices=("ref", "huella"), default="ref",
                    help="ref = con codificador de referencia (ICL); huella = el de ggml-org, solo huella del hablante")
    ap.add_argument("--frases", type=int, default=40, help="cuántas frases del examen (las primeras N)")
    ap.add_argument("--salida", type=Path)
    ap.add_argument("--puerto", type=int, default=qwen.PUERTO + 1)
    ap.add_argument("--puerto-whisper", type=int, default=8183)
    args = ap.parse_args()
    frases = leer_frases()[:args.frases]
    base = MUESTRAS / f"sinteticas_{date.today()}"
    juez = Juez(puerto=args.puerto_whisper)
    resultados = []
    try:
        for m in args.modelos:
            mmproj = qwen.MMPROJ if args.mmproj == "ref" else qwen.MMPROJ_HUELLA
            servidor = qwen.ServidorQwen(MODELOS[m], mmproj, puerto=args.puerto)
            try:
                for ref in args.ref:
                    ref_texto = ref.with_suffix(".txt").read_text(encoding="utf-8").strip()
                    variante = f"qwen-{m}{'' if args.mmproj == 'ref' else '-huella'}_{ref.stem}"
                    carpeta = base / variante
                    carpeta.mkdir(parents=True, exist_ok=True)
                    t_sint = t_audio = 0.0
                    for i, texto in enumerate(frases, start=1):
                        ruta = carpeta / f"{i:02d}.wav"
                        if ruta.exists():
                            continue
                        t0 = time.perf_counter()
                        if servidor.tts(texto, ruta, ref, ref_texto, semilla=1234):
                            t_sint += time.perf_counter() - t0
                            t_audio += duracion_wav(ruta)
                    r = examinar_carpeta_wav(carpeta, frases, juez, variante)
                    r["rtf"] = t_sint / t_audio if t_audio else float("nan")
                    print(f"{variante}: WER {r['wer']:.3f}, parecido {r['parecido']:.3f}, RTF {r['rtf']:.2f}",
                          flush=True)
                    resultados.append(r)
            finally:
                servidor.detener()
    finally:
        juez.cerrar()
    texto = informe(resultados, "—").replace("# Examen de voces", "# Qwen3-TTS para datos sintéticos")
    texto += f"\nMuestras: `{base.relative_to(RAIZ)}/<variante>/NN.wav` (NN = línea de voz_bmo/examen_frases.txt).\n"
    print(texto)
    if args.salida:
        args.salida.write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    main()
