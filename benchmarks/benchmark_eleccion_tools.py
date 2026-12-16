#!/usr/bin/env python3
"""Elección de tool de punta a punta con llama-server: acierto en español, latencia y RAM.

Mismos casos que benchmark_router.py (benchmark_tools + frases reales etiquetadas, si existen).
Cada caso es una conversación nueva (system + few-shots + la frase). Modos:
  completo   todas las tools, con el prefijo fijo en caché (como BMO con "llm_backend": "llamacpp")
  router     solo las k tools que propone llm/router.py (el prompt cambia en cada turno: no hay
             prefijo fijo que reusar más allá del system)
  fg         el router afinado (llm/router_fg.py, FunctionGemma 270M) decide solo; el LLM no se usa
  fg-llm     el router afinado decide si hay tool; el LLM, con todas las tools en caché, recibe
             tool_choice "required" o "none" (no cambia el prompt) y elige la tool y sus argumentos
Acierto: la tool llamada (o «sin tool» si responde texto) es la esperada; como el agente, una
llamada escrita como texto («que_sabes_de_mi{}») cuenta como llamada.

Uso (sin BMO ni otro LLM corriendo):
    ./venv/bin/python benchmarks/benchmark_eleccion_tools.py --modo completo
    ./venv/bin/python benchmarks/benchmark_eleccion_tools.py --modo router --k 5
    ./venv/bin/python benchmarks/benchmark_eleccion_tools.py --modelo models/llm/otro.gguf
"""
import argparse
import contextlib
import glob
import os
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def memoria_mb(pid):
    campos = {}
    for linea in Path(f"/proc/{pid}/status").read_text().splitlines():
        clave, _, valor = linea.partition(":")
        if clave in ("VmRSS", "RssAnon", "RssFile", "VmHWM"):
            campos[clave] = int(valor.split()[0]) / 1024
    return campos


def un_caso(srv, mensajes, tools, tool_choice=None):
    from llm.llamadas_texto import llamada_en_texto
    from llm.opciones import OLLAMA_OPTIONS_ROUTE
    opciones = {**OLLAMA_OPTIONS_ROUTE, "num_predict": 60}
    t0 = time.perf_counter()
    primero, tool, texto, final = None, None, "", {}
    for chunk in srv.chat(messages=mensajes, tools=tools, stream=True, options=opciones, tool_choice=tool_choice):
        msg = chunk.get("message") or {}
        if primero is None and ((msg.get("content") or "").strip() or msg.get("tool_calls")):
            primero = time.perf_counter() - t0
        if msg.get("tool_calls") and tool is None:
            tool = msg["tool_calls"][0]["function"]["name"]
        texto += msg.get("content") or ""
        if chunk.get("done"):
            final = chunk
    if tool is None:
        escrita = llamada_en_texto(texto, tools)
        tool = escrita[0] if escrita else None
    gen = final.get("eval_count", 0) / (final.get("eval_duration", 0) / 1e9) if final.get("eval_duration") else 0
    return tool, primero or (time.perf_counter() - t0), final.get("prompt_eval_count", 0), gen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modo", choices=("completo", "router", "fg", "fg-llm"), default="completo")
    ap.add_argument("--router-gguf", default="models/llm/router-bmo-q8_0.gguf")
    ap.add_argument("--router-metricas", default="models/llm/metricas.json")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--modelo", help="GGUF o modelo de Ollama (por defecto, text_model)")
    ap.add_argument("--ngl", type=int, default=0)
    args = ap.parse_args()

    os.chdir(RAIZ)
    from benchmarks.benchmark_router import casos
    from core.config import load_config
    from llm import llamacpp, router
    from llm.contexto import build_system_prompt, preparar_llm
    from llm.prompts import BASE_SYSTEM_PROMPT, BASE_SYSTEM_PROMPT_COMPACTO
    import tools as registro

    config = load_config("config.json")
    carpeta = tempfile.mkdtemp(prefix="bmo-bench-tools-")
    config.update(llm_backend="llamacpp", llamacpp_cache_dir=carpeta, llamacpp_puerto=8191,
                  llamacpp_ngl=args.ngl, llamacpp_modelo=args.modelo or "")
    with contextlib.redirect_stdout(sys.stderr):
        tools, few_shot, system = preparar_llm(config)
    base_prompt = BASE_SYSTEM_PROMPT_COMPACTO if config["prompt_compacto"] else BASE_SYSTEM_PROMPT
    lista = casos()

    rt = None
    if args.modo == "router":
        turnos = [t for f in sorted(glob.glob("logs/bmo-*.log")) for t in router.turnos_de_log(open(f, errors="ignore"))]
        evaluados = {router.normalizar(t) for t, _, _ in lista}
        rt = router.Router(router.ejemplos_base(tools, few_shot, router.atajos_del_registro())
                           + [(t, x) for t, x in router.ejemplos_aprendidos(turnos)
                              if router.normalizar(t) not in evaluados])
    por_nombre = {t["function"]["name"]: t for t in tools}

    srv = llamacpp.Servidor(config)
    fg = None
    if args.modo.startswith("fg"):
        from llm.router_fg import RouterFG
        fg = RouterFG(config, args.router_gguf, args.router_metricas)
    filas = []
    try:
        t0 = time.perf_counter()
        (fg.servidor if args.modo == "fg" else srv).arrancar()     # en «fg» el LLM no se usa
        carga = time.perf_counter() - t0
        if args.modo in ("completo", "fg-llm"):
            srv.calentar(system, few_shot, tools)
        for texto, esperado, _ in lista:
            if args.modo == "fg":
                tool, _, lat = fg.elegir(texto)
                filas.append((esperado, tool, lat, 0, 0))
                continue
            eleccion = None
            if args.modo == "fg-llm":
                tool_fg, _, lat_fg = fg.elegir(texto)
                eleccion = "required" if tool_fg else "none"
            if rt is None:
                sys_p, tl = system, tools
            else:
                nombres = [t for t, _ in rt.ordenar(texto) if t][:args.k]
                tl = [por_nombre[n] for n in nombres if n in por_nombre]
                sys_p = build_system_prompt(tl, config.get("system_prompt_extras") or "", base_prompt)
            mensajes = [{"role": "system", "content": sys_p}, *few_shot, {"role": "user", "content": texto}]
            tool, lat, n, gen = un_caso(srv, mensajes, tl, eleccion)
            if eleccion:
                lat += lat_fg
            tool = registro.nombre_canonico(tool) if tool else None
            filas.append((esperado, tool, lat, n, gen))
        mem = memoria_mb(srv.proceso.pid) if srv.proceso else {}
        if fg is not None:
            mem_fg = memoria_mb(fg.servidor.proceso.pid)
            mem = {k: mem.get(k, 0) + mem_fg.get(k, 0) for k in mem_fg}
    finally:
        srv.detener()
        if fg is not None:
            fg.detener()
        shutil.rmtree(carpeta, ignore_errors=True)

    ok = [e == t for e, t, *_ in filas]
    for (texto, *_), (e, t, *_) in zip(lista, filas):
        if e != t:
            print(f"  fallo: «{texto}» esperaba {e}, eligió {t}", file=sys.stderr)
    con = [o for o, (e, *_) in zip(ok, filas) if e is not None]
    sin = [o for o, (e, *_) in zip(ok, filas) if e is None]
    lats = sorted(f[2] for f in filas)
    p90 = lats[int(len(lats) * 0.9)]
    etiqueta = f"{Path(srv.modelo).name[:24] if args.modelo else config['text_model']}, {args.modo}" + (f" k={args.k}" if rt else "")
    if args.modo == "fg":
        etiqueta = "router FunctionGemma 270M solo"
    print(f"| {etiqueta} | {sum(ok)}/{len(ok)} ({sum(ok) / len(ok):.0%}) | {sum(con)}/{len(con)} | {sum(sin)}/{len(sin)} "
          f"| {statistics.median(lats):.2f} s / {p90:.2f} s | {statistics.median(f[3] for f in filas):.0f} "
          f"| {statistics.median([f[4] for f in filas if f[4]] or [0]):.1f} | {carga:.1f} s "
          f"| {mem.get('VmHWM', 0):.0f} MB (anón {mem.get('RssAnon', 0):.0f} + archivo {mem.get('RssFile', 0):.0f}) |")


if __name__ == "__main__":
    main()
