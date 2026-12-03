#!/usr/bin/env python3
"""Tokens que aporta cada parte del prompt de BMO (system, few-shots, schemas de tools).

Le pide a Ollama 1 token con cada combinación y lee `prompt_eval_count`. El aporte de cada parte
es su fila menos el mensaje base (solo «hola»). Usar con `python -m benchmarks.medir_prompt`.

Uso:
    ./venv/bin/python -m benchmarks.medir_prompt > benchmarks/results/prompt_tokens.md
"""
import sys

import ollama

from benchmarks.benchmark_llm_ttft import cargar_agente

PREGUNTA = "hola"


def tokens(modelo, mensajes, tools):
    r = ollama.chat(model=modelo, messages=mensajes, tools=tools or None, stream=False,
                    options={"num_predict": 1}, keep_alive=-1, think=False)
    return r["prompt_eval_count"]


def main():
    agente = cargar_agente()
    modelo = agente.TEXT_MODEL
    user = {"role": "user", "content": PREGUNTA}
    system = {"role": "system", "content": agente.SYSTEM_PROMPT}
    fewshots = list(agente.TOOL_FEW_SHOT)
    tools = agente.TOOLS

    base = tokens(modelo, [user], None)
    filas = [
        ("solo el mensaje del usuario", base),
        ("system", tokens(modelo, [system, user], None)),
        ("few-shots", tokens(modelo, [*fewshots, user], None)),
        ("schemas de tools", tokens(modelo, [user], tools)),
        ("TODO junto", tokens(modelo, [system, *fewshots, user], tools)),
    ]
    print(f"# Tokens del prompt por parte\n\nModelo: `{modelo}`. Aporte = filas menos el mensaje base ({base}).\n")
    print("| parte | prompt_eval_count | aporte |\n|---|---|---|")
    for nombre, n in filas:
        print(f"| {nombre} | {n} | {n - base if nombre != 'solo el mensaje del usuario' else '-'} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    main()
