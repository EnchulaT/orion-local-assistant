"""Frases que BMO dice sin pasar por el LLM: se sintetizan una vez al arrancar.

`FRASES_PUENTE` cubren la espera mientras el LLM piensa (Tarea 24). El resto son los textos
literales constantes de `agent.py` (`self._say("...")`) y de `tools/` (`return "SAY::..."`),
copiados tal cual. Si cambias uno de esos textos, cámbialo también aquí (si no, simplemente se
sintetiza en el momento, como antes).
"""

FRASES_PUENTE = ["Mmm…", "A ver…", "Déjame ver.", "Un momento."]

_FRASES_AGENTE = [
    "No pude tomar la foto.",
    "Listo, borré la memoria.",
    "No estoy seguro de cómo hacer eso.",
    "Se venció el tiempo para confirmar, así que no hice nada.",
    "Busqué, pero no encontré nada sobre eso.",
    "No puedo conectarme a internet en este momento.",
    "No pude calcular eso, perdón.",
]

_FRASES_TOOLS = [
    "Listo.",
    "Algo falló al hacer eso.",
    "Listo, abrí YouTube.",
    "No pude abrir YouTube.",
]

# Sin duplicados y en orden estable.
FRASES_CACHE = list(dict.fromkeys(FRASES_PUENTE + _FRASES_AGENTE + _FRASES_TOOLS))
