"""«Ocúltate» / «aparece»: esconde o muestra la culebrita (ui/vista_culebrita.py).

Órdenes de frase completa, como las del modo charla: «no te escondas de mí» o «aparece en la foto»
no cuentan. El router viejo elegía `esconder_cara`, una herramienta que ya no existe (log del 12-dic).
"""
from tools.charla import _orden
from tools.decorator import tool


def _mostrar(context, visible):
    vista = getattr(context, "vista", None)
    if vista is None or not hasattr(vista, "mostrar"):
        return "Ahora no tengo una ventana que esconder."
    vista.mostrar(visible)
    return "SILENCIO"


@tool(
    descripcion="Hides the assistant's floating window",
    patrones=_orden(r"oc[uú]ltate", r"esc[oó]ndete", r"desaparece", r"vete", r"qu[ií]tate",
                    r"(?:esconde|oculta|quita)(?:te)?\s+(?:de\s+la\s+pantalla|el\s+c[ií]rculo|la\s+culebrita|la\s+culebra|la\s+ventana)"),
)
def esconder_culebrita(context=None):
    return _mostrar(context, False)


@tool(
    descripcion="Shows the assistant's floating window",
    patrones=_orden(r"aparece", r"mu[eé]strate", r"vuelve\s+a\s+(?:aparecer|la\s+pantalla)", r"ya\s+no\s+te\s+escondas",
                    r"(?:muestra|ense[nñ]a)\s+(?:el\s+c[ií]rculo|la\s+culebrita|la\s+culebra|la\s+ventana)", r"sal\s+otra\s+vez"),
)
def mostrar_culebrita(context=None):
    return _mostrar(context, True)
