"""«BMO, desaparece» / «BMO, aparece»: esconde o muestra la cara (o la ventana tkinter).

Las órdenes tienen que ser la frase completa (con «bmo», «oye» o «por favor» alrededor): «¿cómo
desaparece un agujero negro?» no debe esconder a BMO."""
from tools.decorator import tool

_ANTES = r"^\W*(?:(?:oye|hey|bmo|vimo|bimo|pimo)\W+)*"
_DESPUES = r"(?:\W+(?:bmo|vimo|bimo|por\s+fa(?:vor)?|porfa))*\W*$"


def _orden(*verbos):
    return [_ANTES + f"(?:{v})" + _DESPUES for v in verbos]


@tool(
    descripcion="Hides BMO's face window from the screen",
    patrones=_orden(r"desaparece", r"esc[oó]ndete", r"oc[uú]ltate", r"m[ií]nim[ií]zate",
                    r"(?:vete|qu[ií]tate|sal)\s+de\s+la\s+pantalla", r"esconde\s+(?:la|tu)\s+cara"),
)
def esconder_cara(context=None):
    # La cara se va al terminar el turno (agent: antes de esperar el wake word) y sale cada vez que
    # lo llamas, hasta «BMO, aparece».
    if context is not None:
        context.cara_escondida = True
    return "SILENCIO"  # «desaparece» no tiene respuesta hablada


@tool(
    descripcion="Shows BMO's face window on the screen again",
    patrones=_orden(r"aparece", r"mu[eé]strate", r"d[eé]jate\s+ver", r"vuelve\s+a\s+la\s+pantalla",
                    r"muestra\s+(?:la|tu)\s+cara", r"sal\s+de\s+nuevo"),
)
def mostrar_cara(context=None):
    if context is not None:
        context.cara_escondida = False
        context.vista.esconder(False)
    return "¡Aquí estoy!"
