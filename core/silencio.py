"""D4: modo silencio explícito. Lo pide el usuario («no me hables por una hora», «modo silencio»); mientras dure,
los avisos hablados esperan (pantalla y notificación salen a su hora) y se dicen al terminar. No calla las
respuestas a lo que el usuario pregunte, ni mueve el volumen del computador: solo la voz PROACTIVA.

Vive en memoria (alcance de sesión): reiniciar el agente lo apaga, nunca deja a Orión mudo de forma permanente.
"""
import datetime as dt
import re

from core import numeros_habla
from core.recordatorios import interpretar, plegar

MAXIMO_H = 12                 # un silencio sin fin dicho no pasa de aquí: nunca mudo para siempre


class ModoSilencio:
    def __init__(self, reloj=dt.datetime.now):
        self._reloj = reloj
        self._hasta = None
        self._activo = False

    def activar(self, hasta=None):
        ahora = self._reloj()
        tope = ahora + dt.timedelta(hours=MAXIMO_H)
        self._activo, self._hasta = True, min(hasta or tope, tope)
        return self._hasta

    def desactivar(self):
        self._activo, self._hasta = False, None

    @property
    def hasta(self):
        return self._hasta if self.activo() else None

    def activo(self):
        if self._activo and self._hasta is not None and self._reloj() >= self._hasta:
            self.desactivar()                              # «Al finalizar el silencio» vuelve solo
        return self._activo


def fin_dicho(texto, ahora=None):
    """Cuándo termina el silencio que pidió la frase: «por una hora», «30 minutos», «hasta las 5». None = sin fin dicho."""
    ahora = ahora or dt.datetime.now()
    t = plegar(texto or "")
    m = re.search(r"\bhasta\s+(?:las?\s+)?(.+)$", t)
    if m:
        cuando = interpretar("recuerdame x a las " + re.sub(r"^las?\s+", "", m.group(1)), ahora).get("cuando")
        if isinstance(cuando, str):
            cuando = dt.datetime.fromisoformat(cuando)
        if cuando and cuando > ahora:
            return cuando
    s = numeros_habla.duracion_segundos(t)
    return ahora + dt.timedelta(seconds=s) if s else None


def de(context):
    """El `ModoSilencio` del agente (se crea la primera vez)."""
    if getattr(context, "silencio", None) is None:
        context.silencio = ModoSilencio()
    return context.silencio
