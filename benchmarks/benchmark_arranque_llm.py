#!/usr/bin/env python3
"""Arranque en frío del LLM con llama-server: sin caché frente a la caché del prompt restaurada del disco.

Va por el mismo camino que el agente (`llm.client.ollama_chat_safe` con "llm_backend": "llamacpp" y
`Servidor.calentar`) con el prompt real (system + few-shots + tools). Mide:
  1. Frío: servidor nuevo, sin archivo de caché → `calentar` procesa el prompt y lo guarda.
  2. Restaurado: servidor nuevo otra vez → `calentar` restaura el archivo.
  En ambos, el primer turno real después («¿Qué hora es?», debe pedir get_time).
  3. Que un resumen de búsqueda (otro prompt) no obligue a reprocesar el prompt principal.
  4. RAM del proceso llama-server (VmRSS) y tamaño del archivo.

Uso (sin BMO corriendo; usa una carpeta de caché aparte para no tocar la del agente):
    ./venv/bin/python benchmarks/benchmark_arranque_llm.py > benchmarks/results/llm_cache_disco.md
    ./venv/bin/python benchmarks/benchmark_arranque_llm.py --ngl 99      # iGPU (Vulkan)
"""
import argparse
import contextlib
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def rss_mb(pid):
    for linea in Path(f"/proc/{pid}/status").read_text().splitlines():
        if linea.startswith("VmRSS:"):
            return int(linea.split()[1]) / 1024
    return 0.0


def turno(chat, modelo, base, tools, pregunta):
    from llm.opciones import OLLAMA_OPTIONS_ROUTE
    t0 = time.perf_counter()
    ttft, nombre, final = None, None, {}
    for chunk in chat(model=modelo, messages=[*base, {"role": "user", "content": pregunta}], tools=tools,
                      stream=True, options=OLLAMA_OPTIONS_ROUTE):
        msg = chunk.get("message") or {}
        if ttft is None and ((msg.get("content") or "").strip() or msg.get("tool_calls")):
            ttft = time.perf_counter() - t0
        if msg.get("tool_calls"):
            nombre = msg["tool_calls"][0]["function"]["name"]
        if chunk.get("done"):
            final = chunk
    return ttft or time.perf_counter() - t0, nombre, final.get("prompt_eval_count", 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ngl", type=int, help="capas en la GPU (por defecto, llamacpp_ngl de la config)")
    args = ap.parse_args()

    import os
    os.chdir(RAIZ)
    from core.config import load_config
    from llm import client, llamacpp
    from llm.contexto import preparar_llm
    from llm.prompts import mensajes_resumen

    config = load_config("config.json")
    carpeta = tempfile.mkdtemp(prefix="bmo-cache-bench-")
    config.update(llm_backend="llamacpp", llamacpp_cache_dir=carpeta)
    if args.ngl is not None:
        config["llamacpp_ngl"] = args.ngl
    with contextlib.redirect_stdout(sys.stderr):
        tools, few_shot, system = preparar_llm(config)
    client.configurar(config)
    modelo = config["text_model"]
    base = [{"role": "system", "content": system}, *few_shot]

    filas = []
    try:
        for etapa in ("frío (sin caché)", "caché restaurada"):
            llamacpp.detener()
            llamacpp._servidor = None
            srv = llamacpp.servidor(config)
            t0 = time.perf_counter()
            srv.arrancar()
            carga = time.perf_counter() - t0
            r = srv.calentar(system, few_shot, tools)
            ttft, tool, n = turno(client.ollama_chat_safe, modelo, base, tools, "¿Qué hora es?")
            filas.append((etapa, carga, r["segundos"], ttft, n, tool, carga + r["segundos"] + ttft))

        # Un resumen de búsqueda (otro prompt) y luego un turno normal: ¿se reprocesa el principal?
        client.ollama_chat_safe(model=modelo, stream=False, options={"num_predict": 30},
                                messages=mensajes_resumen("Nota: el clima en Cali hoy es soleado, 28 grados.",
                                                          "¿cómo está el clima?"))
        ttft_post, tool_post, n_post = turno(client.ollama_chat_safe, modelo, base, tools, "Pon un temporizador de 5 minutos")
        ram = rss_mb(srv.proceso.pid)
        archivo = next(Path(carpeta).glob("bmo-*.bin"))
        tam = archivo.stat().st_size / 1e6
    finally:
        llamacpp.detener()
        shutil.rmtree(carpeta, ignore_errors=True)

    print("# Arranque en frío del LLM: caché del prompt en disco (llama-server)\n")
    print(f"Modelo `{modelo}` (GGUF de Ollama), ngl {config['llamacpp_ngl']}, ctx {config['llamacpp_ctx']}, "
          f"prompt real ({'compacto' if config['prompt_compacto'] else 'completo'}, {len(tools)} tools).\n")
    print("| arranque | cargar servidor | calentar | 1.er turno (TTFT) | tokens procesados en el turno | tool | total hasta el 1.er token |")
    print("|---|---|---|---|---|---|---|")
    for etapa, carga, cal, ttft, n, tool, total in filas:
        print(f"| {etapa} | {carga:.1f} s | {cal:.2f} s | {ttft:.2f} s | {n} | {tool} | **{total:.1f} s** |")
    print(f"\n- Tras un resumen de búsqueda: turno siguiente TTFT {ttft_post:.2f} s, {n_post} tokens "
          f"procesados, tool `{tool_post}`.")
    print(f"- RAM de llama-server (VmRSS): {ram:.0f} MB. Archivo de caché: {tam:.0f} MB.")


if __name__ == "__main__":
    main()
