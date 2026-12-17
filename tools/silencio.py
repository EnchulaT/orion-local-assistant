"""«No me hables por una hora» / «ya puedes hablar»: el modo silencio de los avisos (D4, core/silencio.py).

Órdenes de frase completa. El silencio solo calla la voz proactiva; la pantalla y las notificaciones siguen."""
import datetime as dt

from core import silencio
from tools.decorator import tool

_ANTES = (r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel|bueno|ok|listo|por\s+fa(?:vor)?)\W+)*"
          r"(?:(?:podr[ií]as|puedes|quiero\s+que)\s+)?")
_DESPUES = r"(?:\W+(?:bmo|ori[oó]n|oriel|por\s+fa(?:vor)?|porfa))*\W*$"
_FIN = r"(?:\s+(?:por|durante|hasta|otros)\s+.+)?"


def _orden(*frases):
    # el grupo «texto» deja la frase entera a la mano (de ahí sale el «por una hora»)
    return [_ANTES + f"(?P<texto>{f})" + _DESPUES for f in frases]


@tool(
    descripcion="Mutes spoken reminders and alerts for a while (screen notifications still show)",
    patrones=_orden(r"no\s+me\s+(?:hables|molestes|interrumpas|avises)" + _FIN,
                    r"(?:activa(?:r)?|pon(?:te)?|prende|enciende|entra(?:r)?\s+(?:en|al))\s+(?:el\s+)?modo\s+(?:silencio|no\s+molestar)" + _FIN,
                    r"modo\s+(?:silencio|no\s+molestar)" + _FIN,
                    r"(?:ponte|qu[eé]date)\s+en\s+silencio" + _FIN,
                    r"silencio\s+(?:por|durante|hasta)\s+.+"),
)
def activar_silencio(texto="", context=None):
    modo = silencio.de(context) if context is not None else silencio.ModoSilencio()
    hasta = modo.activar(silencio.fin_dicho(texto))
    cuando = f" hasta las {hasta:%H:%M}" if hasta - dt.datetime.now() < dt.timedelta(hours=silencio.MAXIMO_H - 0.01) else ""
    return (f"Listo, no te hablaré solo{cuando}. Los avisos saldrán en pantalla y te los digo cuando termine el silencio."
            if cuando else "Listo, no te hablaré solo hasta que me digas que puedo hablar. Los avisos saldrán en pantalla.")


@tool(
    descripcion="Ends the silent mode: spoken reminders and alerts are allowed again",
    patrones=_orden(r"ya\s+(?:me\s+)?puedes\s+(?:hablar|hablarme|avisarme)", r"puedes\s+hablar(?:me)?\s+(?:otra\s+vez|de\s+nuevo)",
                    r"(?:quita(?:r)?|desactiva(?:r)?|apaga(?:r)?|termina(?:r)?|sal(?:te)?\s+del|salir\s+del)\s+(?:el\s+)?modo\s+(?:silencio|no\s+molestar)",
                    r"(?:termina(?:r)?|fin\s+d?el|acaba(?:r)?)\s+(?:el\s+)?silencio", r"habla\s+(?:otra\s+vez|de\s+nuevo|normal)"),
)
def terminar_silencio(context=None):
    if context is not None:
        silencio.de(context).desactivar()
    return "Listo, vuelvo a avisarte por voz."
