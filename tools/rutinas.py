"""Rutinas y preferencias confirmadas (J06): Orión PROPONE lo que nota, tú decides.

Tras una acción tuya repetida a la misma hora en 3 días distintos, `observar` propone «sueles X por la tarde»;
queda como propuesta y solo pasa a confirmada si lo dices («confirma la rutina»). Lo rechazado no vuelve.
Lo confirmado solo se LISTA: nunca ejecuta nada por su cuenta."""
from core import preferencias
from tools.decorator import tool

# Acciones tuyas que vale la pena notar (reversibles y hechas a propósito; nunca las de la cola ni las remotas).
OBSERVABLES = {"abrir_app", "abrir_spotify", "spotify_musica", "open_youtube", "reproducir_youtube", "tv_encender",
               "abrir_whatsapp", "abrir_univalle", "mostrar_culebrita"}


def accion_de(nombre, args):
    """«abrir_app:discord», «abrir_spotify»…; None si no es observable."""
    if nombre not in OBSERVABLES:
        return None
    detalle = str((args or {}).get("app") or (args or {}).get("query") or "").strip().lower()
    return f"{nombre}:{detalle}" if nombre == "abrir_app" and detalle else nombre


def _nombre(clave):
    accion = clave.split(":", 1)[1] if ":" in clave else clave
    return accion.replace("abrir_app:", "abrir ").replace("_", " ").replace(":", " ")


def proponer_rutina(nombre, args, ahora=None):
    """Anota la acción; si ya es rutina, el texto que se dice al terminar el turno (o None)."""
    accion = accion_de(nombre, args)
    if not accion:
        return None
    p = preferencias.observar(accion, ahora)
    if not p:
        return None
    return (f"Noto que sueles {_nombre(p['clave'][len('rutina:'):])} por la {p['valor']}. "
            f"¿Lo anoto como rutina? Dime «confirma la rutina» o «esa rutina no».")


def _ultima():
    pend = [p for p in preferencias.pendientes() if p["clave"].startswith("rutina:")]
    return pend[-1] if pend else None


_ANTES = (r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel|s[ií]|bueno|ok|dale|listo|por\s+fa(?:vor)?)\W+)*"
          r"(?:(?:puedes|podr[ií]as)\s+)?")
_DESPUES = r"(?:\W+(?:por\s+fa(?:vor)?|porfa|gracias))*\W*$"


def _orden(*frases):
    return [_ANTES + f"(?:{f})" + _DESPUES for f in frases]


@tool(descripcion="Confirms the last routine Orion proposed after noticing a habit",
      patrones=_orden(r"confirma(?:r)?\s+(?:la|esa)\s+rutina", r"an[oó]ta(?:la|me\s+esa\s+rutina)?\s+(?:como\s+)?rutina",
                      r"s[ií],?\s+an[oó]tala(?:\s+como\s+rutina)?", r"gu[aá]rdala\s+como\s+rutina"))
def confirmar_rutina():
    p = _ultima()
    if not p:
        return "No tengo ninguna rutina por confirmar."
    preferencias.confirmar(p["id"])
    return f"Listo, anoté que sueles {_nombre(p['clave'][len('rutina:'):])} por la {p['valor']}."


@tool(descripcion="Rejects the last routine Orion proposed; it will not be proposed again",
      patrones=_orden(r"esa\s+rutina\s+no", r"no\s+(?:la\s+)?an[oó]tes\s+(?:esa\s+)?(?:rutina)?", r"olvida(?:r)?\s+esa\s+rutina",
                      r"rechaza(?:r)?\s+(?:la|esa)\s+rutina"))
def rechazar_rutina():
    p = _ultima()
    if not p:
        return "No tengo ninguna rutina por rechazar."
    preferencias.rechazar(p["id"])
    return "Entendido, no la anoto ni te la vuelvo a proponer."


@tool(descripcion="Lists the routines and preferences the user has confirmed",
      patrones=_orden(r"(?:qu[eé]|cu[aá]les)\s+rutinas\s+(?:tengo|has\s+anotado|tienes\s+anotadas|conoces)",
                      r"(?:mis|dime\s+mis)\s+rutinas", r"(?:mis|dime\s+mis)\s+preferencias"))
def mis_rutinas():
    v = preferencias.vigentes()
    if not v:
        return "Todavía no tienes rutinas confirmadas."
    partes = [f"{_nombre(k[len('rutina:'):]) if k.startswith('rutina:') else k}: {val}" for k, val in v.items()]
    return "Tus rutinas: " + "; ".join(partes) + "."
