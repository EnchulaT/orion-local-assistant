#!/usr/bin/env python3
"""J04/J05 ampliado: FTS5 contra EmbeddingGemma y BGE-M3 (llama-server --embeddings, como lo usaría el agente) y
una recuperación híbrida (fusión por rangos recíprocos, RRF). Mide acierto top1/top3/top5 en literales, paráfrasis,
español colombiano, negaciones y recuerdos contradictorios; latencia en frío (arranque + primera consulta) y en
caliente (mediana de consultas sueltas) y RAM real (RSS del servidor).

    ./venv/bin/python benchmarks/benchmark_recuperacion_j05.py --modelo models/embeddings/bge-m3-q8_0.gguf [...]
"""
import argparse
import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from benchmarks.corpus_recuperacion import CASOS, COLOMBIANO, CONTRADICTORIOS, DISTRACTORES, NEGACIONES  # noqa: E402
from core.memoria_larga import buscar, recordar  # noqa: E402

SERVIDOR = RAIZ / "llama.cpp" / "build" / "bin" / "llama-server"
# prefijos (consulta, documento) por familia; BGE-M3 no usa. EmbeddingGemma: formato oficial de recuperación.
PREFIJOS = {"embeddinggemma": ("task: search result | query: ", "title: none | text: "),
            "e5": ("query: ", "passage: "), "bge-m3": ("", "")}


def prefijos(modelo):
    n = Path(modelo).name.lower()
    return next((v for k, v in PREFIJOS.items() if k in n), ("", ""))


def construir():
    """→ hechos (lista), pruebas [(grupo, consulta, {indices correctos}, indice_prohibido|None)]."""
    hechos, pruebas = [], []

    def add(h):
        hechos.append(h)
        return len(hechos) - 1
    for h, lit, par in CASOS:
        i = add(h); pruebas += [("literales", lit, {i}, None), ("paráfrasis", par, {i}, None)]
    for h, lit, par in COLOMBIANO:
        i = add(h); pruebas += [("colombiano literal", lit, {i}, None), ("colombiano paráfrasis", par, {i}, None)]
    for afirmado, negado, q_a, q_n in NEGACIONES:
        a, n = add(afirmado), add(negado)
        pruebas += [("negaciones", q_a, {a}, n), ("negaciones", q_n, {n}, a)]   # no debe preferir el opuesto
    for viejo, nuevo, q in CONTRADICTORIOS:
        v, n = add(viejo), add(nuevo)
        pruebas.append(("contradictorios (nuevo primero)", q, {n}, v))
    for d in DISTRACTORES:
        add(d)
    return hechos, pruebas


class Servidor:
    def __init__(self, modelo, hilos=8):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); self.puerto = s.getsockname()[1]
        t0 = time.perf_counter()
        self.p = subprocess.Popen([str(SERVIDOR), "-m", modelo, "--embeddings", "-ngl", "0", "-t", str(hilos), "-c", "2048",
                                   "-b", "2048", "-ub", "2048", "--port", str(self.puerto), "--host", "127.0.0.1", "--no-webui"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.arranque_s = None
        for _ in range(600):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.puerto}/health", timeout=1).read()
                break
            except Exception:
                if self.p.poll() is not None:
                    raise RuntimeError("llama-server no arrancó con " + modelo)
                time.sleep(0.2)
        self.arranque_s = time.perf_counter() - t0
        self.frio_ms = None

    def vectores(self, textos):
        t0 = time.perf_counter()
        r = urllib.request.Request(f"http://127.0.0.1:{self.puerto}/v1/embeddings", method="POST",
                                   data=json.dumps({"input": textos}).encode(), headers={"Content-Type": "application/json"})
        d = json.load(urllib.request.urlopen(r, timeout=120))
        v = np.asarray([x["embedding"] for x in sorted(d["data"], key=lambda x: x["index"])], dtype=float)
        if self.frio_ms is None:
            self.frio_ms = 1000 * (time.perf_counter() - t0)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def rss_mib(self):
        for linea in Path(f"/proc/{self.p.pid}/status").read_text().splitlines():
            if linea.startswith("VmRSS:"):
                return int(linea.split()[1]) / 1024

    def cerrar(self):
        self.p.terminate()
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()


def rank_fts5(hechos, consultas):
    with tempfile.TemporaryDirectory() as c:
        ruta = Path(c) / "p.db"
        for h in hechos:
            recordar(h, ruta=ruta)
        out = []
        for q in consultas:
            textos = buscar(q, n=5, ruta=ruta)
            out.append([hechos.index(t) for t in textos])
        return out


def rank_emb(modelo, hechos, consultas):
    s = Servidor(modelo)
    try:
        pq, pd = prefijos(modelo)
        t0 = time.perf_counter()
        h = np.vstack([s.vectores([pd + x for x in hechos[i:i + 16]]) for i in range(0, len(hechos), 16)])
        indexado_s = time.perf_counter() - t0
        calientes, ranks = [], []
        for q in consultas:
            t1 = time.perf_counter()
            v = s.vectores([pq + q])[0]
            calientes.append(1000 * (time.perf_counter() - t1))
            ranks.append(list(map(int, np.argsort(-(h @ v))[:5])))
        return ranks, {"arranque_s": s.arranque_s, "primera_consulta_ms": s.frio_ms, "consulta_caliente_ms": statistics.median(calientes),
                       "ram_mib": s.rss_mib(), "indexar_s": indexado_s, "indexar_ms_por_recuerdo": 1000 * indexado_s / len(hechos)}
    finally:
        s.cerrar()


def rrf(*rankings, k=60, pesos=None):
    """Fusión por rangos recíprocos de varios rankings por consulta (`pesos` por ranking)."""
    pesos = pesos or [1.0] * len(rankings)
    out = []
    for filas in zip(*rankings):
        puntos = {}
        for fila, w in zip(filas, pesos):
            for pos, i in enumerate(fila):
                puntos[i] = puntos.get(i, 0) + w / (k + pos + 1)
        out.append(sorted(puntos, key=lambda i: -puntos[i])[:5])
    return out


def puntuar(ranks, pruebas):
    grupos = {}
    for r, (g, _, ok, prohibido) in zip(ranks, pruebas):
        d = grupos.setdefault(g, {"n": 0, "top1": 0, "top3": 0, "top5": 0, "opuesto_primero": 0})
        d["n"] += 1
        d["top1"] += bool(r[:1] and r[0] in ok)
        d["top3"] += any(i in ok for i in r[:3])
        d["top5"] += any(i in ok for i in r[:5])
        d["opuesto_primero"] += bool(prohibido is not None and r[:1] == [prohibido])
    return grupos


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--modelo", action="append", default=[])
    ap.add_argument("--salida")
    a = ap.parse_args()
    hechos, pruebas = construir()
    consultas = [p[1] for p in pruebas]
    res = {}
    t0 = time.perf_counter()
    fts = rank_fts5(hechos, consultas)
    res["FTS5"] = {"puntos": puntuar(fts, pruebas), "consulta_caliente_ms": 1000 * (time.perf_counter() - t0) / len(consultas), "ram_mib": 0}
    emb = {}
    for m in a.modelo:
        nombre = Path(m).stem
        emb[nombre], met = rank_emb(m, hechos, consultas)
        res[nombre] = {"puntos": puntuar(emb[nombre], pruebas), **met}
        res[f"FTS5+{nombre} (RRF 1:1)"] = {"puntos": puntuar(rrf(fts, emb[nombre]), pruebas), **met}
        res[f"FTS5+{nombre} (RRF FTS 0,3)"] = {"puntos": puntuar(rrf(fts, emb[nombre], pesos=[0.3, 1.0]), pruebas), **met}
    print(f"{len(hechos)} recuerdos, {len(pruebas)} consultas")
    for nombre, r in res.items():
        print(f"\n## {nombre}  — caliente {r.get('consulta_caliente_ms', 0):.1f} ms, RAM {r.get('ram_mib', 0):.0f} MiB"
              + (f", frío {r['arranque_s']:.1f} s + {r['primera_consulta_ms']:.0f} ms, indexar {r['indexar_ms_por_recuerdo']:.0f} ms/recuerdo" if "arranque_s" in r else ""))
        for g, d in r["puntos"].items():
            print(f"  {g:34s} top1 {d['top1']}/{d['n']}  top3 {d['top3']}/{d['n']}  top5 {d['top5']}/{d['n']}"
                  + (f"  opuesto primero {d['opuesto_primero']}" if d["opuesto_primero"] else ""))
    if a.salida:
        Path(a.salida).write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
