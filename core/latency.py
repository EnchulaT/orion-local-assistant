"""Medición de latencia por turno: marcas de tiempo y línea [LAT] para los logs."""
import json
import time


class TurnLatency:
    """Guarda las marcas de un turno. La primera marca de cada nombre gana."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._marcas = {}
        self._ruta = None

    def mark(self, nombre, t=None):
        if nombre in self._marcas:
            return
        self._marcas[nombre] = self._clock() if t is None else t

    @property
    def ruta(self):
        return self._ruta

    def set_ruta(self, ruta):
        self._ruta = ruta

    def deltas_ms(self):
        if not self._marcas:
            return {}
        base = self._marcas.get("fin_habla", min(self._marcas.values()))
        return {k: round((v - base) * 1000) for k, v in self._marcas.items()}

    def linea_log(self):
        datos = {"ruta": self._ruta, **self.deltas_ms()}
        return "[LAT] " + json.dumps(datos, sort_keys=True, ensure_ascii=False)


def marcar(ctx, nombre, t=None):
    """Registra una marca en ctx.turn_latency si existe; si no, no hace nada."""
    lat = getattr(ctx, "turn_latency", None)
    if lat is not None:
        lat.mark(nombre, t=t)
