#!/usr/bin/env python3
"""Prueba las frases-atajo de todos los tools SIN microfono ni arranque del
agente completo (nada de tkinter/sounddevice/Ollama).

Uso:
    python check_tools.py                  # corre los casos de ejemplo de abajo
    python check_tools.py "pon bad bunny en youtube"
    python check_tools.py "pon X en youtube" "abre spotify" "frase que no debería matchear"

Para cada frase, muestra si matcheo un atajo, que tool/argumentos produjo, y
si el handler corrio sin reventar (sin ejecutar acciones reales: ver DRY_RUN).
"""
import sys

# No ejecutar de verdad abrir navegador / lanzar comandos al probar frases.
DRY_RUN = "--run" not in sys.argv
if not DRY_RUN:
    sys.argv.remove("--run")

import json
import os

import tools  # dispara los register_tool() de system_tools/web_search/vision/telephony

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def _load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[check_tools] No pude leer config.json ({e}); sigo con defaults.")
        return {}


# Frases de ejemplo: cubren atajos nativos (deep_research, youtube) y el tool
# de ejemplo en tools/mis_tools/ejemplos.py. Edita esta lista o pasa tus
# propias frases como argumentos de la línea de comandos.
DEFAULT_CASES = [
    "pon bad bunny en youtube",
    "busca gatos en youtube",
    "abre youtube",
    "investiga a fondo sobre los agujeros negros",
    "abre univalle",
    "que hora es",
    "esto no debería matchear ningún tool",
]


def main():
    config = _load_config()
    summary = tools.load_user_tools(config, force=True)

    print("=" * 70)
    print("TOOLS DE USUARIO CARGADOS")
    print("=" * 70)
    if summary["python"]:
        print("mis_tools/:", ", ".join(summary["python"]))
    if summary["yaml"]:
        print("tools.yaml:", ", ".join(summary["yaml"]))
    if not summary["python"] and not summary["yaml"]:
        print("(ninguno -- tools/mis_tools/ vacío o solo tiene el ejemplo, y tools.yaml sin entradas)")
    for fname, err in summary["failed"]:
        print(f"  [FALLO] {fname}: {err}")

    print()
    print("=" * 70)
    print(f"ATAJOS REGISTRADOS ({len(tools.get_shortcuts())})")
    print("=" * 70)
    for tool_name, source, flag in tools.get_shortcuts():
        flag_note = f"  [requiere config.{flag}=true]" if flag else ""
        print(f"  {tool_name:<20} <- {source!r}{flag_note}")

    cases = sys.argv[1:] or DEFAULT_CASES
    print()
    print("=" * 70)
    print(f"PROBANDO {len(cases)} FRASE(S)" + ("" if DRY_RUN else "  (--run: ejecuta los handlers de verdad)"))
    print("=" * 70)
    for text in cases:
        hit = tools.match_shortcut(text, config)
        if not hit:
            print(f'  "{text}"\n      -> sin match (se lo manda al LLM para que elija tool)\n')
            continue
        tool_name, args = hit
        print(f'  "{text}"\n      -> tool={tool_name!r}  args={args}')
        if DRY_RUN:
            print("      (no ejecutado: usa --run para probar el handler de verdad)\n")
        else:
            result = tools.execute_tool(tool_name, args)
            print(f"      resultado: {result!r}\n")


if __name__ == "__main__":
    main()
