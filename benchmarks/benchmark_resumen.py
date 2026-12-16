"""Resumen hablado de búsquedas: Bonsai 2B contra Qwen3.5-4B, con y sin el texto de las páginas.

    ./venv/bin/python benchmarks/benchmark_resumen.py            # busca de verdad (internet)
    ./venv/bin/python benchmarks/benchmark_resumen.py --modelos models/llm/X.gguf ...

Mide, por modelo y consulta: tiempo hasta el primer token (TTFT, lo que tarda en empezar a hablar),
tiempo total, tokens/s, y guarda las respuestas para juzgar la calidad a mano. Usa el prompt real
(llm/prompts.mensajes_resumen) y el llama-server del proyecto en un puerto aparte (8196).
Resultado: benchmarks/results/resumen.md
"""
import argparse
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core.config import load_config  # noqa: E402
from llm import llamacpp  # noqa: E402
from llm.prompts import mensajes_resumen  # noqa: E402
import tools.web_search as ws  # noqa: E402

CONSULTAS = ["noticias de Cali hoy", "busca las mejores canciones de salsa",
             "quién ganó el último mundial de clubes", "qué pasó con el precio del dólar en Colombia"]
MODELOS = ["models/llm/Ternary-Bonsai-2-2B-Q2_0.gguf", "models/llm/Qwen3.5-4B-Q4_K_M.gguf"]


class _Ctx:
    def __init__(self, config):
        self.config = config


def notas(consulta, config, paginas):
    cfg = {**config, "busqueda_paginas": paginas}
    t0 = time.perf_counter()
    salida = ws.handle_search_web({"query": consulta}, _Ctx(cfg))
    return salida, time.perf_counter() - t0


def resumir(servidor, mensajes):
    t0 = time.perf_counter()
    primero, partes = None, []
    for ev in servidor.chat(messages=mensajes, stream=True, options={"temperature": 0.3, "num_predict": 300}):
        trozo = (ev.get("message") or {}).get("content") or ""
        if trozo and primero is None:
            primero = time.perf_counter() - t0
        partes.append(trozo)
    total = time.perf_counter() - t0
    texto = "".join(partes).strip()
    return texto, primero or total, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="+", default=MODELOS)
    ap.add_argument("--consultas", nargs="+", default=CONSULTAS)
    ap.add_argument("--ngl", type=int, default=None, help="capas en la GPU (Vulkan); por defecto, las de la config")
    ap.add_argument("--salida", default="resumen.md")
    args = ap.parse_args()
    config = load_config()
    if args.ngl is not None:
        config["llamacpp_ngl"] = args.ngl

    print("Buscando (una vez por consulta, sin y con páginas)...", flush=True)
    casos = []
    for c in args.consultas:
        for pag in (0, int(config.get("busqueda_paginas", 3))):
            texto, seg = notas(c, config, pag)
            casos.append({"consulta": c, "paginas": pag, "notas": texto, "busqueda_s": seg})
            print(f"  {c!r} páginas={pag}: {len(texto)} caracteres en {seg:.1f} s", flush=True)

    filas, respuestas = [], []
    for modelo in args.modelos:
        cfg = {**config, "llamacpp_modelo": modelo, "llamacpp_puerto": 8196, "llamacpp_cache_ram_mb": 0}
        srv = llamacpp.Servidor(cfg)
        print(f"\nArrancando {Path(modelo).name}...", flush=True)
        srv.arrancar()
        try:
            resumir(srv, mensajes_resumen("[Web] prueba: calentar", "hola"))   # carga el modelo
            for caso in casos:
                if caso["notas"] in ("SEARCH_EMPTY", "SEARCH_ERROR"):
                    continue
                texto, ttft, total = resumir(srv, mensajes_resumen(caso["notas"], caso["consulta"]))
                tps = len(texto.split()) * 1.3 / max(0.01, total - ttft)
                filas.append((Path(modelo).stem, caso["consulta"], caso["paginas"], len(caso["notas"]),
                              ttft, total, tps))
                respuestas.append((Path(modelo).stem, caso["consulta"], caso["paginas"], texto))
                print(f"  {caso['consulta'][:30]:30s} pág={caso['paginas']} TTFT {ttft:5.1f} s  total {total:5.1f} s"
                      f"  ~{tps:4.1f} tok/s\n    → {texto[:220]}", flush=True)
        finally:
            srv.detener()

    salida = RAIZ / "benchmarks" / "results" / args.salida
    lineas = ["# Resumen de búsquedas: Bonsai 2B vs Qwen3.5-4B", "",
              f"`benchmarks/benchmark_resumen.py`, {time.strftime('%Y-%m-%d %H:%M')}, "
              f"llamacpp_ngl={config.get('llamacpp_ngl')}.", "",
              "| modelo | consulta | páginas | notas (car.) | TTFT s | total s | ~tok/s |", "|---|---|---|---|---|---|---|"]
    lineas += [f"| {m} | {c} | {p} | {n} | {a:.1f} | {t:.1f} | {v:.1f} |" for m, c, p, n, a, t, v in filas]
    lineas += ["", "## Respuestas", ""]
    lineas += [f"**{m}**, «{c}», páginas={p}:\n> {t}\n" for m, c, p, t in respuestas]
    lineas += ["", "Búsqueda: " + ", ".join(f"«{c['consulta']}» pág={c['paginas']} {c['busqueda_s']:.1f} s"
                                            for c in casos)]
    salida.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"\nGuardado en {salida}")


if __name__ == "__main__":
    main()
