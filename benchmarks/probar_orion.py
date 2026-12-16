"""Reproduce grabaciones reservadas con el detector y la compuerta de Orión."""
import argparse
import contextlib
import os
import sys
import wave
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from audio.fast_wakeword import WakeWordFeeder, WAKE_CHUNK
from audio.wakeword_head import DetectorCabeza, umbral_orion
from benchmarks.evaluar_wakeword import DIR_WAKE, clips
from core.config import load_config

HZ = 16000
EVALUACION = DIR_WAKE / "evaluacion"


def reproducir(ruta, detector, umbral, pico_min, solo_primero=False):
    detector.reset()
    feeder = WakeWordFeeder(detector, umbral, pico_min=pico_min)
    disparos = 0
    with wave.open(str(ruta)) as archivo:
        if (archivo.getframerate(), archivo.getnchannels(), archivo.getsampwidth()) != (HZ, 1, 2):
            raise ValueError(f"Se requiere WAV mono PCM 16 bits a 16 kHz en {ruta}")
        duracion = archivo.getnframes() / HZ
        # En escucha continua el extractor ya tiene contexto. Al reiniciar por
        # archivo se perdería el inicio de la palabra durante los primeros 1,28 s.
        # Dos segundos de silencio separan los clips sin aportar picos al feeder.
        silencio = np.zeros(WAKE_CHUNK, dtype=np.int16)
        for _ in range(2 * HZ // WAKE_CHUNK):
            detector.predict(silencio)
        while datos := archivo.readframes(WAKE_CHUNK):
            muestras = np.frombuffer(datos, dtype="<i2").astype(np.float32) / 32768
            if len(muestras) < WAKE_CHUNK:
                muestras = np.pad(muestras, (0, WAKE_CHUNK - len(muestras)))
            if feeder.feed(muestras):
                disparos += 1
                if solo_primero:
                    break
                feeder.reset()
    return disparos, duracion


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--modelo", type=Path, help="por defecto, el detector seleccionado en la configuración")
    ap.add_argument("--frase", choices=("orion", "oye_orion"), default="orion")
    args = ap.parse_args()
    config = load_config(RAIZ / "config.json")
    modelo = args.modelo or RAIZ / (config.get("wake_word_orion") or "models/wakeword_orion_candidato.npz")
    positivas = {d.name: clips(d) for d in sorted((EVALUACION / "positivos").glob(f"{args.frase}_*"))}
    positivas = {nombre: rutas for nombre, rutas in positivas.items() if rutas}
    parecidas = clips(EVALUACION / "parecidas")
    ambiente = clips(EVALUACION / "ambiente")
    if not (positivas and parecidas and ambiente and modelo.is_file()):
        ap.error("Faltan el candidato o los clips reservados de voz, palabras parecidas o ambiente.")
    detector = DetectorCabeza.cargar(modelo, frames=config.get("wake_word_frames"))
    umbral = umbral_orion(config, detector)
    print(f"Detector {modelo.name} con umbral {umbral}")
    pico_min = config.get("wake_word_pico_min")
    with open(os.devnull, "w") as salida:
        def medir(rutas, primero=False):
            with contextlib.redirect_stdout(salida):
                return [reproducir(ruta, detector, umbral, pico_min, primero) for ruta in rutas]

        tasa = n_3m = 0
        for nombre, rutas in positivas.items():
            aciertos = sum(n for n, _ in medir(rutas, True))
            print(f"{nombre}: {aciertos}/{len(rutas)} ({aciertos / len(rutas):.1%})", flush=True)
            if nombre == args.frase + "_3m":
                n_3m, tasa = len(rutas), aciertos / len(rutas)
        confusiones = sum(n for n, _ in medir(parecidas, True))
        print(f"Palabras parecidas: {confusiones}/{len(parecidas)} falsas activaciones.", flush=True)
        resultados = medir(ambiente)
    horas = sum(t for _, t in resultados) / 3600
    falsas = sum(n for n, _ in resultados)
    frecuencia = falsas / horas if horas else float("inf")
    print(f"Ambiente reservado: {falsas} despertares en {horas:.3f} h ({frecuencia:.2f}/h).")
    pasa = n_3m >= 60 and tasa >= 0.95 and horas >= 8 and frecuencia <= 0.5 and confusiones == 0
    print("Cumple los criterios de la prueba grabada." if pasa else "Aún no cumple los criterios de activación.")
    return 0 if pasa else 1


if __name__ == "__main__":
    sys.exit(main())
