"""Llamadas a tools que el modelo escribe como texto en vez de usar tool calling.

Granite 4.1 3B a veces responde `que_sabes_de_mi{}` o `recordar dato:…` como contenido normal:
Ollama no lo reconoce como llamada y BMO lo leía en voz alta («quesabesdemi»). Aquí se reconoce
solo cuando la respuesta ENTERA tiene esa forma, el nombre es de un tool que existe y trae los
argumentos obligatorios.
"""
import json
import re

_CON_JSON = re.compile(r"^\s*([A-Za-z_][\w]*)\s*(\{.*\})\s*\.?\s*$", re.DOTALL)
_SOLO_NOMBRE = re.compile(r"^\s*([A-Za-z_][\w]*)\s*(?:\(\s*\))?\s*\.?\s*$")
_ARG_VALOR = re.compile(r"^\s*([A-Za-z_][\w]*)\s+([A-Za-z_]\w*)\s*:\s*(.+?)\s*$", re.DOTALL)


def _schemas(tools):
    return {(t.get("function") or {}).get("name", "").lower(): t.get("function") or {} for t in tools or []}


def llamada_en_texto(texto, tools):
    """(nombre, argumentos) si `texto` es una llamada escrita a mano a un tool de `tools`; si no, None."""
    if not texto or not texto.strip():
        return None
    schemas = _schemas(tools)
    nombre, args = None, None
    m = _CON_JSON.match(texto)
    if m:
        try:
            args = json.loads(m.group(2))
        except ValueError:
            return None
        nombre = m.group(1)
    elif _SOLO_NOMBRE.match(texto):
        nombre, args = _SOLO_NOMBRE.match(texto).group(1), {}
    elif _ARG_VALOR.match(texto):
        m = _ARG_VALOR.match(texto)
        nombre, args = m.group(1), {m.group(2): m.group(3)}
    if nombre is None or not isinstance(args, dict):
        return None
    f = schemas.get(nombre.lower())
    if f is None:
        return None
    params = f.get("parameters") or {}
    props = params.get("properties") or {}
    if any(k not in props for k in args):
        return None
    if any(r not in args for r in params.get("required") or []):
        return None
    return f.get("name"), args
