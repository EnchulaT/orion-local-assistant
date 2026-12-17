"""F06: lo que se puede responder con datos del propio computador no sale a internet.

`proveedor_local(texto)` dice qué proveedor local atiende una consulta de métricas del equipo (RAM, disco,
CPU, batería, hora). `tools/web_search.handle_search_web` lo consulta ANTES de abrir una conexión: si el
modelo manda «cuánta RAM me queda» a la búsqueda web, la respuesta sale del sistema y no se intenta red.
"""
import re

from core.comprension import plegar

_METRICAS = (
    ("ram", re.compile(r"\b(?:ram[ao]?|memoria(?:\s+ram)?|memoria\s+libre|swap)\b")),
    ("disco", re.compile(r"\b(?:disco|almacenamiento|espacio\s+(?:libre|en)|gigas\s+libres|gigas\s+libre)\b")),
    ("cpu", re.compile(r"\b(?:cpu|procesador|procesadores)\b")),
    ("bateria", re.compile(r"\b(?:bateria|carga\s+del\s+(?:portatil|computador)|cargador)\b")),
    ("hora", re.compile(r"\b(?:que\s+hora\s+es|la\s+hora\s+actual|hora\s+es)\b")),
)
# Preguntas por algo del mundo, no del equipo: «qué es la memoria RAM», «precio de un disco duro».
_MUNDO = re.compile(r"\b(?:que\s+(?:es|son|significa)|precio|comprar|cuesta|mejor|mejores|diferencia|como\s+funciona|"
                    r"tutorial|recomienda|marca|modelo|oferta|venden)\b")
_PROPIO = re.compile(r"\b(?:mi|mis|me\s+queda|me\s+quedan|tengo|tiene\s+el\s+(?:equipo|pc|computador)|esta\s+usando|"
                     r"esta\s+gastando|esta\s+ocupando|libre|libres|en\s+uso|queda|quedan|cuant[oa]s?|uso)\b")


def proveedor_local(texto):
    """«ram», «disco», «cpu», «bateria», «hora» o None si no es una métrica del propio equipo."""
    t = plegar(texto)
    if _MUNDO.search(t) and not re.search(r"\bmi\b|\bme\s+queda", t):
        return None
    for nombre, rx in _METRICAS:
        if rx.search(t) and (nombre == "hora" or _PROPIO.search(t)):
            return nombre
    return None


def responder(texto, context=None):
    """Respuesta hablada con datos locales, o None si no hay proveedor local para eso."""
    prov = proveedor_local(texto)
    if prov is None:
        return None
    if prov == "bateria":
        import tools
        r = tools.registry.execute_tool("battery_status", {}, context)
        r = r[5:] if isinstance(r, str) and r.startswith("SAY::") else r
        return r if isinstance(r, str) and r else None
    if prov == "hora":
        import datetime as dt
        return dt.datetime.now().strftime("Son las %H:%M.")
    from tools import estado_pc
    return estado_pc.respuesta(texto if prov != "ram" else texto + " ram")
