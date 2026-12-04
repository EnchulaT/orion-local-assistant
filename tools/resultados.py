"""Qué hace el agente con lo que devuelve un tool (el «protocolo de resultados»).

Los tools nuevos devuelven texto y `@tool` lo envuelve en `SAY::` (se dice tal cual). Los códigos
de abajo son los de los tools built-in; los prefijos `*_RESULT::` / `*_ERROR::` son legados y se
dicen igual que `SAY::`. Cualquier otro texto se toma como notas de búsqueda que el LLM resume.
"""
from collections import namedtuple

# tipo: "nada" | "decir" | "camara" | "pantalla" | "confirmar" | "resumir" | "resumir_profundo"
# "SILENCIO" es la forma de que un tool actúe sin decir nada (tipo "nada").
Resultado = namedtuple("Resultado", "tipo valor")

FRASES = {
    "INVALID_ACTION": "No estoy seguro de cómo hacer eso.",
    "SEARCH_EMPTY": "Busqué, pero no encontré nada sobre eso.",
    "SEARCH_ERROR": "No puedo conectarme a internet en este momento.",
    "CALC_ERROR": "No pude calcular eso, perdón.",   # prefijo CALC_ERROR::, su detalle no se dice
}
DECIR_LO_QUE_SIGUE = ("SAY::", "TIME_RESULT::", "BATTERY_RESULT::", "CALC_RESULT::", "TIMER_RESULT::",
                      "TIMER_ERROR::")
INICIO_DEEP_RESEARCH = "DEEP RESEARCH RESULTS"


def interpretar(resultado):
    """Resultado(tipo, valor) para el texto que devolvió un tool."""
    if not resultado:
        return Resultado("nada", None)
    if resultado == "SILENCIO":
        return Resultado("nada", None)
    if resultado == "IMAGE_CAPTURE_TRIGGERED":
        return Resultado("camara", None)
    if resultado == "SCREEN_CAPTURE_TRIGGERED":
        return Resultado("pantalla", None)
    if resultado.startswith("CONFIRM_ACTION::"):
        return Resultado("confirmar", resultado.split("::", 1)[1])
    codigo = resultado.split("::", 1)[0]
    if codigo in FRASES and (resultado == codigo or resultado.startswith(codigo + "::")):
        return Resultado("decir", FRASES[codigo])
    if resultado.startswith(DECIR_LO_QUE_SIGUE):
        return Resultado("decir", resultado.split("::", 1)[1])
    if resultado.startswith(INICIO_DEEP_RESEARCH):
        return Resultado("resumir_profundo", resultado)
    return Resultado("resumir", resultado)
