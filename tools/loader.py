"""Auto-descubrimiento de tools del usuario.

Dos fuentes, ninguna requiere editar tools/__init__.py:

  1. tools/mis_tools/*.py  -> se importa cada archivo (los decoradores @tool
     se registran solos al importarse). Archivos que empiezan con "_" se ignoran.
  2. tools.yaml (raíz del proyecto) -> acciones simples sin Python
     (abrir una URL o lanzar un comando).

Un archivo roto NO tumba a BMO: se imprime el error y se sigue con el resto.
"""
import importlib.util
import os
import re
import shlex
import subprocess
import sys
import traceback
import urllib.parse
import webbrowser

from tools.decorator import build_schema
from tools.registry import register_tool

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_DIR = os.path.dirname(_TOOLS_DIR)
MIS_TOOLS_DIR = os.path.join(_TOOLS_DIR, "mis_tools")
YAML_PATH = os.path.join(_PROJECT_DIR, "tools.yaml")

_loaded = False


def _load_python_tools():
    loaded, failed = [], []
    if not os.path.isdir(MIS_TOOLS_DIR):
        return loaded, failed
    for fname in sorted(os.listdir(MIS_TOOLS_DIR)):
        if not fname.endswith(".py") or fname.startswith("_"):
            continue
        path = os.path.join(MIS_TOOLS_DIR, fname)
        mod_name = f"tools.mis_tools.{fname[:-3]}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
            loaded.append(fname)
        except Exception as e:
            failed.append((fname, e))
            print(f"[TOOLS] No pude cargar mis_tools/{fname}: {e}", flush=True)
            traceback.print_exc()
    return loaded, failed


# --- tools.yaml -------------------------------------------------------------

def _fill(template, args, quote=False):
    """Sustituye {huecos} en `template` con los args (sin eval, sin shell)."""
    out = template
    for key, value in args.items():
        out = out.replace("{" + key + "}", urllib.parse.quote(str(value)) if quote else str(value))
    return out


def _make_yaml_handler(entry, name, huecos=()):
    url = entry.get("abrir_url")
    command = entry.get("comando")
    reply = entry.get("respuesta") or "Listo."
    error_reply = entry.get("respuesta_error") or "No pude hacer eso."

    if isinstance(command, str):
        command = shlex.split(command)

    def handler(args=None, context=None):
        args = dict(args or {})
        # Un tool de un solo hueco acepta "value"/"query" si el LLM los manda así.
        if len(huecos) == 1 and huecos[0] not in args:
            for alt in ("value", "query", "text", "input"):
                if alt in args:
                    args[huecos[0]] = args.pop(alt)
                    break
        missing = [h for h in huecos if h not in args]
        if missing:
            return "SAY::Me faltó saber " + ", ".join(missing) + "."
        try:
            if url:
                from core import red
                if not red.hay_internet():
                    return "SAY::" + red.MENSAJE
                if not webbrowser.open(_fill(url, args, quote=True)):
                    return "SAY::" + error_reply
            elif command:
                argv = [_fill(tok, args) for tok in command]
                # Sin shell: lo que dicte la voz nunca se interpreta como comando.
                subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                return "SAY::" + error_reply
        except Exception as e:
            print(f"[TOOLS] tools.yaml '{name}' falló: {e}", flush=True)
            return "SAY::" + error_reply
        return "SAY::" + _fill(reply, args)

    return handler


def _load_yaml_tools():
    loaded, failed = [], []
    if not os.path.exists(YAML_PATH):
        return loaded, failed
    try:
        import yaml
    except ImportError:
        print("[TOOLS] Hay un tools.yaml pero falta PyYAML (pip install pyyaml). Se ignora.", flush=True)
        return loaded, failed
    try:
        with open(YAML_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception as e:
        print(f"[TOOLS] tools.yaml inválido: {e}", flush=True)
        return loaded, [("tools.yaml", e)]

    for i, entry in enumerate(data.get("tools") or []):
        try:
            frases = entry.get("frases") or []
            name = entry.get("nombre") or f"yaml_tool_{i + 1}"
            if not frases:
                raise ValueError("falta 'frases'")
            if not (entry.get("abrir_url") or entry.get("comando")):
                raise ValueError("falta 'abrir_url' o 'comando'")

            huecos = sorted({h for fr in frases for h in re.findall(r"\{(\w+)\}", fr)})
            params = {h: {"type": "string", "description": h.replace("_", " "), "required": True} for h in huecos}
            descripcion = entry.get("descripcion") or f"Run the action '{name}'."
            schema = build_schema(name, descripcion, params, frases)
            register_tool(name, schema, _make_yaml_handler(entry, name, huecos),
                          aliases=entry.get("aliases"), phrases=frases)
            loaded.append(name)
        except Exception as e:
            failed.append((entry.get("nombre", f"#{i + 1}") if isinstance(entry, dict) else f"#{i + 1}", e))
            print(f"[TOOLS] tools.yaml, entrada {i + 1}: {e}", flush=True)
    return loaded, failed


def load_user_tools(config=None, force=False):
    """Carga mis_tools/ y tools.yaml. Idempotente. Devuelve un resumen."""
    global _loaded
    if _loaded and not force:
        return {"python": [], "yaml": [], "failed": []}
    _loaded = True
    py_ok, py_bad = _load_python_tools()
    ym_ok, ym_bad = _load_yaml_tools()
    if py_ok or ym_ok:
        print(f"[TOOLS] Cargados: {', '.join(py_ok + ym_ok)}", flush=True)
    return {"python": py_ok, "yaml": ym_ok, "failed": py_bad + ym_bad}
