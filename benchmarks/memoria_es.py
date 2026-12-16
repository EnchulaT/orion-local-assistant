"""Prueba exploratoria con datos ficticios. Ejecutar desde la raíz del proyecto."""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.memoria_larga import buscar, recordar

# Un control literal y una paráfrasis por hecho.
CASOS = [
    ("Mi perro se llama Coco", "nombre de mi perro", "¿Cómo se llama mi mascota?"),
    ("Viajo a Pasto en julio", "viajo a Pasto", "¿Cuál es mi destino de vacaciones?"),
    ("Guardé las llaves en el cajón", "dónde guardé las llaves", "¿Dónde dejé el llavero?"),
    ("Practico natación los viernes", "cuándo practico natación", "¿Qué día voy a nadar?"),
    ("Mi hermana vive en Medellín", "dónde vive mi hermana", "¿En qué ciudad reside mi hermana?"),
    ("Prefiero desayunar arepas", "qué prefiero desayunar", "¿Qué como por la mañana?"),
    ("Estudio francés por la noche", "cuándo estudio francés", "¿Qué idioma aprendo?"),
    ("Trabajo en una biblioteca", "dónde trabajo", "¿Cuál es mi lugar de empleo?"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--modelo", default="models/llm/tiny-aya-global-q4_k_m.gguf")
    args = ap.parse_args()
    hechos, literales, variantes = map(list, zip(*CASOS))
    consultas = literales + variantes
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / "prueba.db"
        for hecho in hechos:
            recordar(hecho, ruta=ruta)
        inicio = time.perf_counter()
        fts = [buscar(q, n=1, ruta=ruta) == [h] for q, h in zip(consultas, hechos * 2)]
        print(f"FTS5 {1000*(time.perf_counter()-inicio)/len(consultas):.2f} ms/consulta")
    inicio = time.perf_counter()
    salida = subprocess.check_output([
        "llama.cpp/build/bin/llama-embedding", "-m", args.modelo, "-ngl", "0",
        "-t", "4", "-c", "512", "-b", "512", "--pooling", "mean", "--embd-output-format", "array",
        "-p", "\n".join(hechos + consultas)], text=True)
    vectores = np.asarray(json.loads(salida))
    n = len(hechos)
    assert len(vectores) == n * 3
    vecinos = (vectores[n:] @ vectores[:n].T).argmax(axis=1)
    print(f"Lote con carga y {3*n} textos en {time.perf_counter()-inicio:.2f} s")
    for metodo, aciertos in [("FTS5", fts), (args.modelo, vecinos == np.arange(2*n) % n)]:
        print(f"{metodo} literales {sum(aciertos[:n])}/{n}, paráfrasis {sum(aciertos[n:])}/{n}")


if __name__ == "__main__":
    main()
