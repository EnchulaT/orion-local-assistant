"""Memoria de largo plazo («recuerda que…»). Solo se registra con "memoria_larga": true en config.json
(apagada, estos tools ni se ofrecen al LLM: no gastan tokens del prompt)."""
import json

from core import memoria_larga as memoria
from tools import tool


def _encendida():
    try:
        with open("config.json", encoding="utf-8") as f:
            return bool(json.load(f).get("memoria_larga"))
    except (OSError, ValueError):
        return False


if _encendida():
    @tool(descripcion="Remember a fact the user asks to remember.",
          frases=["recuerda que {dato}", "acuerdate de que {dato}"])
    def recordar(dato: str):
        memoria.recordar(dato)
        return f"Listo, recordaré que {dato}."

    @tool(descripcion="Say what you remember about the user.",
          frases=["qué sabes de mí", "qué recuerdas de mí", "qué te he dicho que recuerdes"])
    def que_sabes_de_mi():
        datos = memoria.listar()
        return ("Recuerdo que " + "; ".join(datos) + ".") if datos else "Todavía no me has pedido recordar nada."

    @tool(descripcion="Forget a remembered fact.", frases=["olvida que {dato}", "olvida lo de {dato}"])
    def olvidar(dato: str):
        n = memoria.olvidar(dato)
        return "Listo, lo olvidé." if n else "No tenía nada guardado sobre eso."
