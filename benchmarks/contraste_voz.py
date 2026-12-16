"""Compara el coseno a secas con el margen frente a un perfil de ambiente.
No guarda vectores ni sonidos. Separa por archivo tanto voces como ambiente.
"""
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from benchmarks.calibrar_hablante import MODELO, DIR_WAKE, dividir, ventanas
from audio.hablante import VerificadorVoz, leer_wav


def centro(vectores):
    media = np.mean(vectores, axis=0)
    return media / np.linalg.norm(media)


def main():
    verificador = VerificadorVoz(MODELO)

    def voz(archivos):
        return np.array([e for p in archivos if (e := verificador.embedding(*leer_wav(p))) is not None])

    def ruido(archivos):
        datos = []
        for p in archivos:
            muestras, sr = leer_wav(p)
            for audio in ventanas(muestras, sr, nivel_min=0.018):
                e = verificador.embedding(audio, sr)
                if e is not None:
                    datos.append(e)
        return np.array(datos)

    clips = sorted((RAIZ / "benchmarks/corpus").glob("*.wav"))
    archivos = sorted((DIR_WAKE / "ambiente_largo").glob("*.wav"))
    if not clips or not archivos:
        sys.exit("Faltan grabaciones.")
    referencia, frases = map(voz, dividir(clips))
    cortas = voz(sorted((DIR_WAKE / "positivos").glob("*/act_*.wav")))
    negativos, prueba = map(ruido, dividir(archivos))
    perfil = centro(referencia)
    ambiente = centro(negativos)
    print("Muestras en entrenamiento y evaluación:", len(referencia), len(negativos), len(frases), len(cortas), len(prueba))
    for coef in (0, 0.5, 1):
        vector = perfil - coef * ambiente
        umbral = max(negativos @ vector) + 0.01
        print(f"coef={coef}, umbral={umbral:.4f}, frases {sum(frases @ vector >= umbral)}/{len(frases)}, "
              f"activaciones {sum(cortas @ vector >= umbral)}/{len(cortas)}, "
              f"ambiente {sum(prueba @ vector >= umbral)}/{len(prueba)}")


if __name__ == "__main__":
    main()
