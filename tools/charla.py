"""«BMO, hablemos» / «chao BMO»: entra y sale del modo charla (core/charla.py).

Órdenes de frase completa (como ventana_bmo): «ya no quiero pizza» no termina la charla."""
from tools.decorator import tool

_ANTES = (r"^\W*(?:(?:oye|hey|bmo|vimo|bimo|pimo|ori[oó]n|oriel|uriel|orien|oriol|bueno|ok|listo|por\s+fa(?:vor)?)\W+)*"
          r"(?:(?:podr[ií]as|puedes|ser[aá]\s+que\s+puedes|quiero\s+que)\s+)?")
_DESPUES = r"(?:\W+(?:bmo|vimo|bimo|ori[oó]n|oriel|uriel|orien|oriol|por\s+fa(?:vor)?|porfa|un\s+rato|un\s+ratico|amigo))*\W*$"


def _orden(*frases):
    return [_ANTES + f"(?:{f})" + _DESPUES for f in frases]


@tool(
    descripcion="Starts conversation mode: keeps listening without the wake word",
    # «Al modo charla, por favor» (log del 12-dic) caía al router, que lo APAGABA.
    patrones=_orden(r"hablemos", r"charlemos", r"conversemos",
                    r"(?:(?:al|a|activa(?:r)?|prende|enciende|pon(?:te)?|ponme|entra(?:r)?\s+al?|cambia(?:r)?\s+al?"
                    r"|pasa(?:r)?\s+al?|vamos\s+al?)\s+(?:el\s+)?)?modo\s+(?:charla|conversaci[oó]n)",
                    r"vamos\s+a\s+(?:hablar|charlar)",
                    r"qu[eé]date\s+escuch[aá]ndo(?:me)?", r"escuchame\s+sin\s+que\s+te\s+llame",
                    r"(?:quiero|quieres)\s+(?:hablar|charlar)(?:\s+contigo)?"),
)
def activar_charla(context=None):
    if context is not None:
        context.charla.activar()
    return "Dale, te escucho sin que me llames. Cuando quieras parar, dime: ya no."


@tool(
    descripcion="Ends conversation mode: waits for the wake word again",
    patrones=_orden(r"chao", r"chau", r"adi[oó]s", r"hasta\s+luego", r"nos\s+vemos", r"ya\s+no(?:\s+m[aá]s)?",
                    r"(?:termina|terminemos|acaba|para)\s+(?:la\s+)?charla", r"modo\s+normal",
                    r"(?:apaga(?:r|s)?|desactiva(?:r|s)?|quita(?:r|s)?|termina(?:r|s)?|sal(?:te)?\s+del|salir\s+del)\s+(?:el\s+)?modo\s+"
                    r"(?:charla|habla(?:r)?|conversaci[oó]n)",
                    r"deja\s+de\s+escuchar(?:me)?", r"(?:dejemos|deja)\s+de\s+hablar", r"no\s+hablemos\s+m[aá]s",
                    r"ya\s+terminamos", r"eso\s+es\s+todo"),
)
def terminar_charla(context=None):
    if context is not None:
        context.charla.desactivar()
    return "Listo. Llámame cuando me necesites."
