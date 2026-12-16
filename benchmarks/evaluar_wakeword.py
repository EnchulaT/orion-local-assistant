"""Mide el wake word con TUS grabaciones: ¿qué variante de la frase reconoce mejor y con qué umbral?

Para cada variante de `benchmarks/wakeword/positivos/<frase>/` calcula, por umbral, cuántos de tus
intentos activarían a BMO (recall). Con los negativos (palabras parecidas, tu corpus de frases y el
ruido ambiente) calcula cuántas activaciones falsas habría. Puntúa igual que el agente: mismo
modelo, fragmentos de 1280 muestras y compuerta de volumen (> 200).

    ./venv/bin/python benchmarks/evaluar_wakeword.py
    ./venv/bin/python benchmarks/evaluar_wakeword.py --umbrales 0.3,0.4,0.5
"""
import argparse
import csv
import re
import sys
import unicodedata
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402

CHUNK = 1280            # 80 ms a 16 kHz, como el agente
COMPUERTA = 200         # el agente solo llama a predict() si el pico del fragmento supera esto
UMBRALES_DEFECTO = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7)
DIR_WAKE = RAIZ / "benchmarks" / "wakeword"
DIR_CORPUS = RAIZ / "benchmarks" / "corpus"


def recall(puntajes, umbral):
    """Fracción de intentos cuyo puntaje máximo alcanza el umbral."""
    return sum(1 for p in puntajes if p >= umbral) / len(puntajes) if puntajes else 0.0


def eventos(serie, umbral, refractario_s=2.0):
    """Activaciones en una serie [(segundo, puntaje)]: cruces hacia arriba del umbral,
    ignorando los que ocurren dentro de `refractario_s` tras otra activación."""
    n, ultimo, arriba = 0, None, False
    for t, p in serie:
        if p >= umbral:
            if not arriba and (ultimo is None or t - ultimo >= refractario_s):
                n += 1
                ultimo = t
            arriba = True
        else:
            arriba = False
    return n


def leer_wav(ruta):
    with wave.open(str(ruta)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def _clave(modelo):
    return next(iter(modelo.prediction_buffer))


def serie_de_puntajes(modelo, audio):
    """[(segundo, puntaje)] por fragmento, con la misma compuerta de volumen del agente."""
    modelo.reset()
    serie, ultimo, clave = [], 0.0, None
    for i in range(0, len(audio) - CHUNK + 1, CHUNK):
        trozo = audio[i:i + CHUNK]
        if np.max(np.abs(trozo)) > COMPUERTA:
            modelo.predict(trozo)
            clave = clave or _clave(modelo)
            ultimo = float(list(modelo.prediction_buffer[clave])[-1])
        serie.append((i / 16000, ultimo))
    return serie


def puntaje_clip(modelo, audio):
    return max((p for _, p in serie_de_puntajes(modelo, audio)), default=0.0)


def cargar_modelo(ruta):
    from openwakeword.model import Model
    return Model(wakeword_model_paths=[str(ruta)])


def clips(directorio):
    return sorted(Path(directorio).glob("*.wav"))


def negativos_del_corpus(palabra="bmo"):
    """Frases del corpus que NO contienen la frase de activación."""
    ruta = DIR_CORPUS / "corpus.csv"
    if not ruta.exists():
        return []
    def normalizar(texto):
        return unicodedata.normalize("NFD", texto.casefold()).replace("\u0301", "")

    patron = re.compile(rf"\b{re.escape(normalizar(palabra))}\b")
    with open(ruta, encoding="utf-8", newline="") as f:
        return [DIR_CORPUS / fila["archivo"] for fila in csv.DictReader(f)
                if not patron.search(normalizar(fila["texto"]))]


def main():
    ap = argparse.ArgumentParser(description="Evalúa el wake word con tus grabaciones.")
    ap.add_argument("--modelo", default=str(RAIZ / "wakeword.onnx"))
    ap.add_argument("--umbrales", default=",".join(str(u) for u in UMBRALES_DEFECTO))
    args = ap.parse_args()
    umbrales = [float(u) for u in args.umbrales.split(",")]
    modelo = cargar_modelo(args.modelo)

    variantes = {d.name: clips(d) for d in sorted((DIR_WAKE / "positivos").glob("*")) if d.is_dir()}
    variantes = {k: v for k, v in variantes.items() if v}
    if not variantes:
        print("No hay positivos en benchmarks/wakeword/positivos/. Graba primero con grabar_wakeword.py.")
        return 1

    pos = {k: [puntaje_clip(modelo, leer_wav(c)) for c in v] for k, v in variantes.items()}
    parecidas = [puntaje_clip(modelo, leer_wav(c)) for c in clips(DIR_WAKE / "parecidas")]
    habla = [puntaje_clip(modelo, leer_wav(c)) for c in negativos_del_corpus()]
    amb = clips(DIR_WAKE / "ambiente")
    series_amb = [(serie_de_puntajes(modelo, leer_wav(c)), len(leer_wav(c)) / 16000) for c in amb]
    minutos = sum(d for _, d in series_amb) / 60

    print("## Puntajes de tus intentos (máximo por clip)\n")
    print("| Variante | clips | mediana | mín | máx |")
    print("|---|---|---|---|---|")
    for k, p in pos.items():
        print(f"| «{k.replace('_', ' ')}» | {len(p)} | {np.median(p):.2f} | {min(p):.2f} | {max(p):.2f} |")

    print("\n## Intentos que SÍ activarían a BMO (recall) por umbral\n")
    print("| Variante | " + " | ".join(f"≥{u}" for u in umbrales) + " |")
    print("|---|" + "---|" * len(umbrales))
    for k, p in pos.items():
        print(f"| «{k.replace('_', ' ')}» | " + " | ".join(f"{100 * recall(p, u):.0f} %" for u in umbrales) + " |")

    print("\n## Activaciones FALSAS por umbral\n")
    print("| Fuente | n | " + " | ".join(f"≥{u}" for u in umbrales) + " |")
    print("|---|---|" + "---|" * len(umbrales))
    if parecidas:
        print(f"| palabras parecidas (clips que activan) | {len(parecidas)} | "
              + " | ".join(str(sum(1 for p in parecidas if p >= u)) for u in umbrales) + " |")
    if habla:
        print(f"| tus frases normales (clips que activan) | {len(habla)} | "
              + " | ".join(str(sum(1 for p in habla if p >= u)) for u in umbrales) + " |")
    if series_amb:
        print(f"| ruido ambiente (activaciones por minuto, {minutos:.1f} min) | - | "
              + " | ".join(f"{sum(eventos(s, u) for s, _ in series_amb) / minutos:.2f}" for u in umbrales) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
