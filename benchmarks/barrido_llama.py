#!/usr/bin/env python3
"""Barridos de llama-server sobre una sola máquina (E18…E25): mismo prompt real, un parámetro que varía.

Cada punto arranca su propio llama-server (`llm.llamacpp.Servidor`), manda `--repeticiones` veces el mismo pedido
(la primera es de calentamiento y se descarta de la mediana) y anota primer token, tokens por segundo y RAM
del proceso. Con `--carga N` lanza N procesos que queman CPU durante la medición (la «contención» de E18:
lo que pasa cuando el reconocimiento de voz o la voz compiten por los mismos núcleos).

Uso (¡arranca servidores reales! no lo llames sin saber lo que va a medir):
    ./venv/bin/python benchmarks/barrido_llama.py hilos --modelo models/llm/Ternary-Bonsai-2-2B-Q2_0.gguf
Salida: benchmarks/results/<nombre>.md y .json (con --salida).
"""
import argparse
import json
import multiprocessing
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core.config import load_config  # noqa: E402
from llm import llamacpp  # noqa: E402
from llm.opciones import OLLAMA_OPTIONS_CHAT  # noqa: E402
from llm.prompts import PROMPT_CHARLA  # noqa: E402

PREGUNTA = "Cuéntame en pocas frases qué puedo hacer un domingo lluvioso en Cali."


def _quemar(parar):
    x = 0
    while not parar.is_set():
        x = (x * 31 + 7) % 1000003


class Carga:
    """N procesos que ocupan CPU mientras dura el bloque `with`."""
    def __init__(self, n):
        self.n, self.parar, self.procesos = n, multiprocessing.Event(), []

    def __enter__(self):
        for _ in range(self.n):
            p = multiprocessing.Process(target=_quemar, args=(self.parar,), daemon=True)
            p.start()
            self.procesos.append(p)
        return self

    def __exit__(self, *a):
        self.parar.set()
        for p in self.procesos:
            p.join(timeout=3)


def rss_gb(proceso):
    try:
        for linea in open(f"/proc/{proceso.pid}/status"):
            if linea.startswith("VmRSS:"):
                return int(linea.split()[1]) / 1024 ** 2
    except (OSError, AttributeError):
        pass
    return 0.0


def medir(modelo, repeticiones=4, puerto=8330, **ajustes):
    """→ {ttft_s, tok_s, rss_gb, arranque_s, truncado} de un llama-server con `ajustes` (llamacpp_hilos, _ctx, _ngl…)."""
    cfg = load_config()
    cfg.update(llamacpp_modelo=str(modelo), llamacpp_puerto=puerto, llamacpp_cache_ram_mb=0, **ajustes)
    servidor = llamacpp.Servidor(cfg)
    t0 = time.perf_counter()
    servidor.arrancar()
    arranque = time.perf_counter() - t0
    ttfts, vels, cortes = [], [], 0
    try:
        for i in range(repeticiones):
            t = time.perf_counter()
            primero, fin, pedido = None, {}, [{"role": "system", "content": PROMPT_CHARLA},
                                              {"role": "user", "content": f"{PREGUNTA} (intento {i})"}]
            for ev in servidor.chat(messages=pedido, stream=True, options={**OLLAMA_OPTIONS_CHAT, "num_predict": 80, "temperature": 0}):
                if primero is None and (ev.get("message") or {}).get("content"):
                    primero = time.perf_counter() - t
                if ev.get("done"):
                    fin = ev
            total = time.perf_counter() - t
            if i == 0:
                continue                                           # calentamiento
            tokens = fin.get("eval_count") or 1
            ttfts.append(primero or total)
            vels.append(tokens / max(0.01, total - (primero or 0)))
            cortes += fin.get("done_reason") == "length"
        return {"ttft_s": round(statistics.median(ttfts), 3), "tok_s": round(statistics.median(vels), 1),
                "rss_gb": round(rss_gb(servidor.proceso), 2), "arranque_s": round(arranque, 1), "n": len(ttfts)}
    finally:
        servidor.detener()


def tabla(titulo, parametro, filas):
    sal = [f"## {titulo}", "", f"| {parametro} | primer token (s) | tok/s | RAM GB | arranque s |", "|---|---|---|---|---|"]
    for etiqueta, r in filas:
        sal.append(f"| {etiqueta} | {r['ttft_s']} | {r['tok_s']} | {r['rss_gb']} | {r['arranque_s']} |")
    return "\n".join(sal) + "\n"


def cmd_hilos(args):
    resultados = {}
    for carga in args.carga:
        filas = []
        with Carga(carga):
            for h in args.hilos:
                r = medir(args.modelo, args.repeticiones, llamacpp_hilos=h, llamacpp_ctx=args.ctx, llamacpp_ngl=0)
                print(f"carga={carga} hilos={h}: {r}", flush=True)
                filas.append((h, r))
        resultados[carga] = filas
    return resultados


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hilos", help="E18: cantidad de hilos de llama.cpp en CPU, con y sin carga competidora")
    h.add_argument("--modelo", required=True)
    h.add_argument("--hilos", type=int, nargs="+", default=[1, 2, 4, 6, 8, 12, 16])
    h.add_argument("--carga", type=int, nargs="+", default=[0, 4], help="procesos que queman CPU a la vez (0 = equipo libre)")
    h.add_argument("--ctx", type=int, default=4096)
    h.add_argument("--repeticiones", type=int, default=4)
    h.add_argument("--salida", type=Path)
    args = ap.parse_args(argv)
    res = cmd_hilos(args)
    if args.salida:
        md = [f"# E18 — hilos de llama.cpp en CPU\n\nModelo `{Path(args.modelo).name}`, contexto {args.ctx}, {args.repeticiones - 1} medidas por punto "
              f"(mediana; la primera corrida se descarta), {time.strftime('%Y-%m-%d %H:%M')}.\n"]
        for carga, filas in res.items():
            md.append(tabla("Equipo libre" if carga == 0 else f"Con {carga} procesos quemando CPU", "hilos", filas))
        args.salida.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
        args.salida.with_suffix(".json").write_text(json.dumps({str(k): [(e, r) for e, r in v] for k, v in res.items()}, indent=1), encoding="utf-8")
        print("Guardado en", args.salida.with_suffix(".md"))


if __name__ == "__main__":
    main()
