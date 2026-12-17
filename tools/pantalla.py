"""«¿Qué dice la pantalla?» (J14/J15): lee la pantalla SOLO cuando se pide y SOLO con permiso.

Orden de menor a mayor costo (core/pantalla.py): título de la ventana activa → OCR local de una captura puntual
→ aviso de que haría falta visión (que sigue retirada: aquí no se carga ningún modelo). La captura exige
`captura_permitida` y además cada uso pide permiso por pantalla (no es una herramienta reversible)."""
import re

from core import pantalla
from tools.decorator import tool

_MAX_HABLADO = 400          # caracteres que se dicen en voz alta; el resto no se lee


def _hablar(lectura):
    texto = re.sub(r"\s+", " ", lectura.texto or "").strip()
    if lectura.fuente == "ocr":
        corto = texto if len(texto) <= _MAX_HABLADO else texto[:_MAX_HABLADO].rsplit(" ", 1)[0] + "…"
        return f"En la pantalla dice: {corto}"
    if lectura.necesita_vision:
        base = f"La ventana activa es {texto}. " if texto else ""
        return base + "Para eso tendría que ver la imagen y esa función está apagada; solo puedo leer texto."
    base = f"La ventana activa es {texto}. " if texto else ""
    if "sin permiso" in lectura.detalle:
        return base + "No tengo permiso de captura; actívalo en la configuración si quieres que lea el contenido."
    return base + "No pude leer lo que hay dentro."


@tool(
    descripcion="Reads what is on the screen when the user asks (window title and OCR of a single capture)",
    patrones=[r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel)\W+)*(?:(?:puedes|podr[ií]as)\s+)?"
              r"(?:lee(?:me)?|qu[eé]\s+(?:dice|hay\s+en|hay\s+escrito\s+en)|dime\s+qu[eé]\s+(?:dice|hay\s+en))\s+"
              r"(?:lo\s+que\s+(?:dice|hay\s+en)\s+)?(?:la|mi|esta)\s+pantalla\W*$"],
)
def leer_pantalla(context=None):
    config = getattr(context, "config", None) or {}
    return "SAY::" + _hablar(pantalla.leer(config))
