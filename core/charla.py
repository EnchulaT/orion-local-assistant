"""Modo charla: «BMO, hablemos» y BMO te escucha sin que digas «bmo» en cada turno.

Termina con «chao BMO» / «ya no» o solo, tras `inactividad_s` sin un turno aceptado. Lo que oye
pasa por un filtro (audio/hablante.FiltroCharla) para no contestarle a la tele ni a otra gente.
"""
import time


class ModoCharla:
    def __init__(self, inactividad_s=120.0, reloj=time.monotonic):
        self.inactividad_s = float(inactividad_s)
        self._reloj = reloj
        self.activa = False
        self._ultimo = 0.0

    def activar(self):
        self.activa = True
        self._ultimo = self._reloj()

    def desactivar(self):
        self.activa = False

    def turno_aceptado(self):
        self._ultimo = self._reloj()

    def vencida(self):
        """Activa pero sin hablarle hace más de inactividad_s."""
        return self.activa and self._reloj() - self._ultimo >= self.inactividad_s
