#!/usr/bin/env python3
"""J04: FTS5 (la memoria larga real) contra embeddings locales, con las mismas consultas etiquetadas.

Mide, por método: aciertos en el 1.er puesto y entre los 3 primeros (consultas literales y paráfrasis), latencia por
consulta y RAM máxima del proceso de embeddings. Los embeddings salen de `llama-embedding` con los modelos que se le
pasen (`--modelo`, repetible). Con modelos de generación (Tiny Aya, Qwen…) el vector es un promedio de estados
ocultos, no un modelo de embeddings «especializado»: ese candidato (p. ej. un e5/bge/EmbeddingGemma multilingüe) hay
que descargarlo con autorización.

    ./venv/bin/python benchmarks/benchmark_recuperacion.py [--modelo ruta.gguf ...] [--salida resultados.json]
"""
import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from benchmarks.corpus_recuperacion import CASOS, DISTRACTORES  # noqa: E402
from core.memoria_larga import buscar, recordar  # noqa: E402

LLAMA_EMBEDDING = RAIZ / "llama.cpp" / "build" / "bin" / "llama-embedding"


def corpus():
    hechos = [c[0] for c in CASOS] + DISTRACTORES
    consultas = [c[1] for c in CASOS] + [c[2] for c in CASOS]
    esperado = list(range(len(CASOS))) * 2
    return hechos, consultas, esperado


def puntuar(rankings, esperado, n):
    """rankings[i] = índices de hecho ordenados por relevancia. Devuelve {grupo: (top1, top3, total)}."""
    salida = {}
    for nombre, tramo in (("literales", slice(0, n)), ("paráfrasis", slice(n, 2 * n))):
        r, e = rankings[tramo], esperado[tramo]
        salida[nombre] = (sum(1 for x, y in zip(r, e) if x[:1] == [y]), sum(1 for x, y in zip(r, e) if y in x[:3]), len(e))
    return salida


def con_fts5(hechos, consultas):
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / "p.db"
        for h in hechos:
            recordar(h, ruta=ruta)
        t0 = time.perf_counter()
        rankings = []
        for q in consultas:
            textos = buscar(q, n=3, ruta=ruta)
            rankings.append([hechos.index(t) for t in textos])
        return rankings, 1000 * (time.perf_counter() - t0) / len(consultas), 0, 0.0


def _pico_rss(proceso, caja):
    ruta = Path(f"/proc/{proceso.pid}/status")
    while proceso.poll() is None:
        try:
            for linea in ruta.read_text().splitlines():
                if linea.startswith("VmHWM:"):
                    caja[0] = max(caja[0], int(linea.split()[1]))
        except OSError:
            break
        time.sleep(0.05)


# Modelos de embeddings especializados: usan el pooling de su GGUF y piden un prefijo distinto para consulta y documento.
PREFIJOS = {"e5": ("query: ", "passage: "),
            "embeddinggemma": ("task: search result | query: ", "title: none | text: "),
            "bge-m3": ("", "")}


def _prefijos(modelo):
    nombre = Path(modelo).name.lower()
    return next((v for k, v in PREFIJOS.items() if k in nombre), None)


def vectores(modelo, textos, hilos):
    pooling = [] if _prefijos(modelo) else ["--pooling", "mean"]
    cmd = [str(LLAMA_EMBEDDING), "-m", modelo, "-ngl", "0", "-t", str(hilos), "-c", "512", "-b", "512", *pooling,
           "--embd-output-format", "array", "-p", "\n".join(textos)]
    proceso = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    caja = [0]
    hilo = threading.Thread(target=_pico_rss, args=(proceso, caja), daemon=True)
    hilo.start()
    t0 = time.perf_counter()
    salida, _ = proceso.communicate()
    segundos = time.perf_counter() - t0
    hilo.join(1)
    v = np.asarray(json.loads(salida), dtype=float)
    return v / np.linalg.norm(v, axis=1, keepdims=True), segundos, caja[0] / 1024


def con_embeddings(modelo, hechos, consultas, hilos):
    pre = _prefijos(modelo) or ("", "")
    hechos, consultas = [pre[1] + t for t in hechos], [pre[0] + t for t in consultas]
    v, segundos, rss = vectores(modelo, hechos + consultas, hilos)
    h, q = v[:len(hechos)], v[len(hechos):]
    orden = np.argsort(-(q @ h.T), axis=1)
    # Latencia por consulta = codificar UNA consulta (la carga del modelo se informa aparte).
    _, uno, _ = vectores(modelo, consultas[:1], hilos)
    return [list(map(int, f[:3])) for f in orden], 1000 * uno, rss, segundos


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--modelo", action="append", default=[], help="GGUF con el que calcular embeddings (repetible)")
    ap.add_argument("--hilos", type=int, default=8)
    ap.add_argument("--salida")
    a = ap.parse_args()
    hechos, consultas, esperado = corpus()
    n = len(CASOS)
    filas = [("FTS5 (bm25, memoria larga real)",) + con_fts5(hechos, consultas)]
    for m in a.modelo:
        filas.append((Path(m).name,) + con_embeddings(m, hechos, consultas, a.hilos))
    resultado = []
    print(f"{len(hechos)} recuerdos ({n} con respuesta + {len(DISTRACTORES)} distractores), {len(consultas)} consultas\n")
    print("| método | literales top1 / top3 | paráfrasis top1 / top3 | ms por consulta | RAM máx (MiB) | carga+lote (s) |")
    print("|---|---|---|---|---|---|")
    for nombre, rankings, ms, rss, lote in filas:
        p = puntuar(rankings, esperado, n)
        print(f"| {nombre} | {p['literales'][0]}/{n} · {p['literales'][1]}/{n} | {p['paráfrasis'][0]}/{n} · {p['paráfrasis'][1]}/{n} "
              f"| {ms:.1f} | {rss:.0f} | {lote:.1f} |")
        resultado.append({"metodo": nombre, "puntos": p, "ms_por_consulta": ms, "ram_max_mib": rss, "lote_s": lote})
    if a.salida:
        Path(a.salida).write_text(json.dumps(resultado, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
