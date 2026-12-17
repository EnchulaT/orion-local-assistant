"""«Sube el volumen», «pon el volumen al 40», «silencia»: volumen del computador (H07, `core/volumen.py`).
Lo que nombra la tele («sube el volumen de la tele») no entra aquí: lo atiende control_tv."""
import re

from core import volumen
from core.numeros_habla import numero
from tools.registry import register_tool

PASO = 10


def handle_volumen_pc(args=None, context=None):
    a = args or {}
    accion = re.sub(r"\W", "", str(a.get("accion", "")).lower())
    if accion in ("silencia", "silenciar", "mutea", "mute", "calla"):
        return "SAY::" + volumen.silenciar(True)[3]
    if accion in ("activa", "desilencia", "quitasilencio", "unmute"):
        return "SAY::" + volumen.silenciar(False)[3]
    nivel = a.get("nivel")
    if nivel not in (None, ""):
        n = numero(str(nivel).replace("%", "").strip())
        return "SAY::" + (volumen.poner(n)[3] if n is not None else "No entendí qué volumen poner.")
    if accion in ("sube", "subir", "aumenta", "mas", "subele"):
        return "SAY::" + volumen.cambiar(+PASO)[3]
    if accion in ("baja", "bajar", "reduce", "menos", "bajale"):
        return "SAY::" + volumen.cambiar(-PASO)[3]
    return "SAY::¿Subo, bajo o fijo el volumen?"


_NO_TELE = r"(?!.*\b(?:tele|tv|televisor|televisi[oó]n)\b)"
_PRE = r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel)\W+)*(?:(?:por\s+favor|puedes|podr[ií]as)\s+)?" + _NO_TELE
register_tool(
    "volumen_pc",
    {"type": "function", "function": {
        "name": "volumen_pc",
        "description": "Changes the volume of the computer's speakers: raise, lower, mute, or set an exact level.",
        "parameters": {"type": "object", "properties": {
            "accion": {"type": "string", "description": "sube, baja, silencia or activa."},
            "nivel": {"type": "string", "description": "Exact level 0-100, e.g. 40."}}}}},
    handle_volumen_pc,
    aliases=["set_volume", "subir_volumen", "bajar_volumen", "volume"],
    patterns=[_PRE + r"(?:pon(?:me)?|ponle|fija|deja|d[eé]jame)\s+(?:el\s+)?volumen\s+(?:al?|en)\s+(?P<nivel>\w+)"
                     r"(?:\s*(?:%|por\s*ciento))?\W*$",
              _PRE + r"(?P<accion>sube|baja|aumenta|reduce)(?:me|le)?\s+(?:el|al)\s+volumen\W*$",
              _PRE + r"(?P<accion>silencia|mutea|calla)(?:\s+(?:el\s+)?(?:sonido|audio|volumen|computador))?\W*$",
              _PRE + r"(?P<accion>desilencia|activa\s*el\s*sonido|quita\s+el\s+silencio)\W*$"],
)
