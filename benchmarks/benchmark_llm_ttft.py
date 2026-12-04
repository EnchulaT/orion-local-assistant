#!/usr/bin/env python3
"""Tiempo hasta el primer token (TTFT) y tok/s del LLM de BMO, con el prompt real.

Arma los mensajes igual que benchmarks/benchmark_tools.py (SYSTEM_PROMPT, TOOL_FEW_SHOT y TOOLS
de agent.py) y llama por el mismo camino que el agente (`ollama_chat_safe`: keep_alive y
think=False donde aplica). Por cada pregunta hace 5 llamadas en streaming y mide el tiempo hasta
el primer chunk con texto o con tool_call. La corrida 1 se reporta aparte (puede incluir la carga
del modelo); la mediana de las corridas 2 a 5 muestra si Ollama reusa la caché del prefijo
(`prompt_eval_count` debería bajar mucho).

Uso (con `ollama serve` corriendo; NO mientras BMO está en uso, compiten por la CPU):
    ./venv/bin/python benchmarks/benchmark_llm_ttft.py --etiqueta cpu > benchmarks/results/llm_cpu.md
    # Reinicia Ollama con: OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1 ollama serve
    ./venv/bin/python benchmarks/benchmark_llm_ttft.py --etiqueta vulkan > benchmarks/results/llm_vulkan.md
"""
import argparse
import contextlib
import statistics
import sys
import time
from pathlib import Path

PREGUNTAS = [
    ("abierta", "¿Por qué el cielo es azul? Explícamelo en dos frases."),
    ("tool", "¿Qué hora es?"),
]
CORRIDAS = 5


RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def cargar_agente():
    """Lo que el agente le manda al LLM (tools, few-shots, system prompt, opciones), sin cargar el
    agente ni su GUI: el mismo llm.contexto.preparar_llm que usa agent.py al arrancar."""
    from types import SimpleNamespace
    from core.config import load_config
    from llm.client import ollama_chat_safe
    from llm.contexto import preparar_llm
    from llm.opciones import OLLAMA_OPTIONS_ROUTE
    config = load_config(RAIZ / "config.json")
    # Los avisos de carga de tools van a stderr para no ensuciar el reporte en markdown.
    with contextlib.redirect_stdout(sys.stderr):
        tools, few_shot, system_prompt = preparar_llm(config)
    return SimpleNamespace(CURRENT_CONFIG=config, TEXT_MODEL=config["text_model"], TOOLS=tools,
                           TOOL_FEW_SHOT=few_shot, SYSTEM_PROMPT=system_prompt,
                           OLLAMA_OPTIONS_ROUTE=OLLAMA_OPTIONS_ROUTE, ollama_chat_safe=ollama_chat_safe)


def medir(agente, modelo, pregunta):
    mensajes = [
        {"role": "system", "content": agente.SYSTEM_PROMPT},
        *agente.TOOL_FEW_SHOT,
        {"role": "user", "content": pregunta},
    ]
    t0 = time.perf_counter()
    ttft = None
    final = None
    for chunk in agente.ollama_chat_safe(model=modelo, messages=mensajes, tools=agente.TOOLS,
                                          stream=True, options=agente.OLLAMA_OPTIONS_ROUTE):
        msg = chunk.get("message") or {}
        if ttft is None and ((msg.get("content") or "").strip() or msg.get("tool_calls")):
            ttft = time.perf_counter() - t0
        if chunk.get("done"):
            final = chunk
    final = final or {}
    eval_dur = (final.get("eval_duration") or 0) / 1e9
    return {
        "ttft_ms": round((ttft if ttft is not None else time.perf_counter() - t0) * 1000),
        "prompt_eval_count": final.get("prompt_eval_count") or 0,
        "prompt_eval_ms": round((final.get("prompt_eval_duration") or 0) / 1e6),
        "tok_s": round((final.get("eval_count") or 0) / eval_dur, 1) if eval_dur else 0.0,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--etiqueta", default="sin etiqueta", help="nombre de la configuración (cpu, vulkan...)")
    ap.add_argument("--modelo", help="modelo de Ollama (por defecto, el text_model del agente)")
    args = ap.parse_args()

    agente = cargar_agente()
    modelo = args.modelo or agente.TEXT_MODEL
    print(f"# TTFT del LLM: {args.etiqueta}\n")
    print(f"Modelo: `{modelo}`. {CORRIDAS} corridas por pregunta; prompt real del agente.\n")
    print("| pregunta | corrida | TTFT (ms) | prompt_eval_count | prompt_eval (ms) | tok/s |")
    print("|---|---|---|---|---|---|")
    for nombre, pregunta in PREGUNTAS:
        res = [medir(agente, modelo, pregunta) for _ in range(CORRIDAS)]
        r1 = res[0]
        print(f"| {nombre} | 1 | {r1['ttft_ms']} | {r1['prompt_eval_count']} | {r1['prompt_eval_ms']} | {r1['tok_s']} |")
        resto = res[1:]
        med = {k: statistics.median(r[k] for r in resto) for k in r1}
        print(f"| {nombre} | mediana 2–{CORRIDAS} | {med['ttft_ms']:.0f} | {med['prompt_eval_count']:.0f} | "
              f"{med['prompt_eval_ms']:.0f} | {med['tok_s']:.1f} |")


if __name__ == "__main__":
    main()
