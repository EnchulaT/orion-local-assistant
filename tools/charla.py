"""«BMO, hablemos» / «chao BMO»: entra y sale del modo charla (core/charla.py).

Órdenes de frase completa (como ventana_bmo): «ya no quiero pizza» no termina la charla."""
from tools.decorator import tool

_ANTES = r"^\W*(?:(?:oye|hey|bmo|vimo|bimo|pimo|bueno|ok|listo)\W+)*"
_DESPUES = r"(?:\W+(?:bmo|vimo|bimo|por\s+fa(?:vor)?|porfa|un\s+rato|un\s+ratico|amigo))*\W*$"


def _orden(*frases):
    return [_ANTES + f"(?:{f})" + _DESPUES for f in frases]


@tool(
    descripcion="Starts conversation mode: BMO keeps listening without the wake word",
    patrones=_orden(r"hablemos", r"charlemos", r"conversemos", r"modo\s+charla", r"vamos\s+a\s+(?:hablar|charlar)",
                    r"qu[eé]date\s+escuch[aá]ndo(?:me)?", r"escuchame\s+sin\s+que\s+te\s+llame",
                    r"(?:quiero|quieres)\s+(?:hablar|charlar)(?:\s+contigo)?"),
)
def activar_charla(context=None):
    if context is not None:
        context.charla.activar()
    return "¡Dale! Te escucho sin que me llames. Cuando quieras parar, dime: chao BMO."


@tool(
    descripcion="Ends conversation mode: BMO waits for the wake word again",
    patrones=_orden(r"chao", r"chau", r"adi[oó]s", r"hasta\s+luego", r"nos\s+vemos", r"ya\s+no(?:\s+m[aá]s)?",
                    r"(?:termina|terminemos|acaba|para)\s+(?:la\s+)?charla", r"modo\s+normal",
                    r"deja\s+de\s+escuchar(?:me)?", r"(?:dejemos|deja)\s+de\s+hablar", r"no\s+hablemos\s+m[aá]s",
                    r"ya\s+terminamos", r"eso\s+es\s+todo"),
)
def terminar_charla(context=None):
    if context is not None:
        context.charla.desactivar()
    return "Listo. Cuando me necesites, dime BMO."
