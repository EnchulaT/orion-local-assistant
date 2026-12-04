#!/usr/bin/env python3
"""Arma tu perfil de voz para el modo charla (models/hablante/perfil.npy) con tus grabaciones.

Por defecto usa benchmarks/corpus/*.wav (frases tuyas grabadas con benchmarks/grabar_corpus.py).
El perfil es un vector de 256 números: queda en models/ (no versionado) y no sale del computador.

    ./venv/bin/python scripts/perfil_voz.py [archivos.wav ...]
"""
import glob
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from audio.hablante import VerificadorVoz, leer_wav, nivel  # noqa: E402

MODELO = RAIZ / "models/hablante/wespeaker_en_voxceleb_resnet34.onnx"
SALIDA = RAIZ / "models/hablante/perfil.npy"


def main(rutas):
    rutas = rutas or sorted(glob.glob(str(RAIZ / "benchmarks/corpus/*.wav")))
    if not rutas:
        sys.exit("No hay grabaciones: pasa archivos .wav o graba con benchmarks/grabar_corpus.py.")
    v = VerificadorVoz(MODELO)
    embs = []
    for r in rutas:
        muestras, sr = leer_wav(r)
        if nivel(muestras) < 0.01:
            continue
        e = v.embedding(muestras, sr)
        if e is not None:
            embs.append(e)
    if len(embs) < 5:
        sys.exit(f"Muy pocas grabaciones útiles ({len(embs)}); hacen falta al menos 5.")
    perfil = np.mean(embs, axis=0)
    perfil /= np.linalg.norm(perfil)
    np.save(SALIDA, perfil.astype(np.float32))
    parecidos = [float(e @ perfil) for e in embs]
    print(f"Perfil guardado en {SALIDA} con {len(embs)} grabaciones "
          f"(parecido con ellas: mín {min(parecidos):.2f}, mediana {np.median(parecidos):.2f}).")


if __name__ == "__main__":
    main(sys.argv[1:])
