#!/usr/bin/env python3
"""Calibra el verificador de voz (modo charla y puerta de voz) contra la grabación de ausencia.

Para cada umbral de coseno con tu perfil, mide:
  - qué % de TUS clips lo supera (positivos: mitad impar de benchmarks/corpus/*.wav y las
    activaciones reales benchmarks/wakeword/positivos/*/act_*.wav);
  - qué % de las ventanas con sonido de benchmarks/wakeword/ambiente_largo/*.wav lo supera
    (negativos: la casa, la TV y la gente sin ti).

El perfil se arma con la mitad par del corpus; así no se evalúa con los clips que lo formaron.
No escribe models/hablante/perfil.npy.

    ./venv/bin/python benchmarks/calibrar_hablante.py [--informe ruta.md]
"""
import argparse
import datetime
import glob
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from audio.hablante import VerificadorVoz, leer_wav, nivel  # noqa: E402

MODELO = RAIZ / "models/hablante/wespeaker_en_voxceleb_resnet34.onnx"
DIR_WAKE = RAIZ / "benchmarks/wakeword"
UMBRALES = [round(0.40 + 0.05 * i, 2) for i in range(12)]  # 0,40 … 0,80


def ventanas(audio, sr, segundos=3.0, nivel_min=0.04):
    """Trozos sin solapar de `segundos` que tienen sonido (nivel ≥ nivel_min)."""
    paso = int(segundos * sr)
    out = []
    for i in range(0, len(audio) - paso + 1, paso):
        v = audio[i:i + paso]
        if nivel(v) >= nivel_min:
            out.append(v)
    return out


def tabla(pos, neg, umbrales):
    """Filas (umbral, % de positivos ≥ umbral, % de negativos ≥ umbral)."""
    filas = []
    for u in umbrales:
        p = 100 * sum(x >= u for x in pos) / len(pos) if pos else 0
        n = 100 * sum(x >= u for x in neg) / len(neg) if neg else 0
        filas.append((u, round(p), round(n)))
    return filas


def dividir(rutas):
    """(para armar el perfil, para evaluar): índices pares e impares."""
    return rutas[0::2], rutas[1::2]


def _markdown(filas, n_pos, n_neg, perfil_n):
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    lineas = [f"# Calibración del verificador de voz ({ahora})", "",
              f"Perfil con {perfil_n} clips del corpus (mitad par). Positivos evaluados: {n_pos}. "
              f"Ventanas de ambiente con sonido (negativos): {n_neg}.", "",
              "| umbral | % tus clips ≥ umbral | % ambiente ≥ umbral |", "|---|---|---|"]
    lineas += [f"| {u:.2f} | {p} % | {n} % |" for u, p, n in filas]
    return "\n".join(lineas) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Calibra el verificador de voz contra el ambiente.")
    ap.add_argument("--informe", help="ruta .md donde escribir la tabla (además de stdout)")
    ap.add_argument("--instalado", action="store_true", help="usa perfil.npy y evalúa solo activaciones fuera del corpus")
    ap.add_argument("--nivel", type=float, default=0.04)
    args = ap.parse_args()

    corpus = sorted(glob.glob(str(RAIZ / "benchmarks/corpus/*.wav")))
    perfil_rutas, eval_rutas = dividir(corpus)
    activaciones = sorted(glob.glob(str(DIR_WAKE / "positivos/*/act_*.wav")))
    ambiente = sorted(glob.glob(str(DIR_WAKE / "ambiente_largo/*.wav")))
    if not perfil_rutas or not ambiente:
        sys.exit("Faltan grabaciones: benchmarks/corpus/*.wav y benchmarks/wakeword/ambiente_largo/*.wav.")

    if args.instalado:
        v = VerificadorVoz(MODELO, MODELO.with_name("perfil.npy"))
        if v.perfil is None or not activaciones:
            sys.exit("Falta perfil o activaciones de prueba.")
        perfil, eval_rutas, embs_perfil = v.perfil, [], []
    else:
        v = VerificadorVoz(MODELO)
        embs_perfil = []
        for r in perfil_rutas:
            muestras, sr = leer_wav(r)
            if nivel(muestras) < 0.01:
                continue
            e = v.embedding(muestras, sr)
            if e is not None:
                embs_perfil.append(e)
        if len(embs_perfil) < 5:
            sys.exit(f"Muy pocas grabaciones útiles para el perfil ({len(embs_perfil)}); hacen falta al menos 5.")
        perfil = np.mean(embs_perfil, axis=0)
        perfil /= np.linalg.norm(perfil)

    def coseno(muestras, sr):
        e = v.embedding(muestras, sr)
        return None if e is None else float(e @ perfil)

    pos = []
    for r in eval_rutas + activaciones:
        muestras, sr = leer_wav(r)
        c = coseno(muestras, sr)
        if c is not None:
            pos.append(c)
    neg = []
    for r in ambiente:
        muestras, sr = leer_wav(r)
        for v_audio in ventanas(muestras, sr, nivel_min=args.nivel):
            c = coseno(v_audio, sr)
            if c is not None:
                neg.append(c)

    filas = tabla(pos, neg, UMBRALES)
    texto = _markdown(filas, len(pos), len(neg), len(embs_perfil))
    if args.instalado:
        texto = texto.replace("Perfil con 0 clips del corpus (mitad par).", "Perfil instalado, solo activaciones.")
    texto += f"Nivel mínimo de ambiente {args.nivel}, máximo coseno de ambiente {max(neg, default=0):.4f}.\n"
    print(texto)
    if args.informe:
        Path(args.informe).write_text(texto, encoding="utf-8")
        print(f"Informe en {args.informe}")


if __name__ == "__main__":
    main()
