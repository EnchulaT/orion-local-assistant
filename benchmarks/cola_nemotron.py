"""Compara el cierre del reconocedor en orden alternado, sin grabar, subir ni imprimir frases."""
import csv
from pathlib import Path
from statistics import mean, median, quantiles
import sys

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from benchmarks.benchmark_stt_corpus import CORPUS, _NemotronStreaming, config_agente
from benchmarks.metricas import _normalizar, errores_palabras


def main():
    cfg = config_agente()
    motor = _NemotronStreaming(RAIZ / cfg["nemotron_dir"], "es")
    with open(CORPUS / "corpus.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    motor.transcribe(CORPUS / filas[0]["archivo"])
    colas = (0.64, 0.8)
    datos = {cola: [] for cola in colas}
    diferentes = 0
    for i, fila in enumerate(filas):
        textos = set()
        for cola in colas[::1 if i % 2 else -1]:
            motor.stt.cola_s = cola
            salida, tiempo = motor.transcribe(CORPUS / fila["archivo"])
            textos.add(_normalizar(salida))
            errores, palabras = errores_palabras(fila["texto"], salida)
            datos[cola].append((tiempo * 1000, errores, palabras, int(not salida)))
        diferentes += len(textos) > 1
    for cola, mediciones in datos.items():
        ms, errores, palabras, vacios = zip(*mediciones)
        print(f"Cierre {cola:.2f} s, WER {sum(errores)}/{sum(palabras)} = {sum(errores)/sum(palabras):.2%}, "
              f"vacíos {sum(vacios)}, media {mean(ms):.0f} ms, p50 {median(ms):.0f} ms, "
              f"p90 {quantiles(ms, n=10, method='inclusive')[8]:.0f} ms")
    print(f"Transcripciones distintas tras normalizar {diferentes}/{len(filas)}")


if __name__ == "__main__":
    main()
