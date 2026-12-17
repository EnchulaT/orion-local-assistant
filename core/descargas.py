"""G16: avisar cuando termina una descarga, sin anuncios repetidos.

Mira las carpetas de descargas buscando archivos parciales (`.part` de Firefox, `.crdownload` de Chrome,
`.aria2`, `.download`…). Una descarga seguida pasa por uno de estos finales, y cada uno se anuncia UNA vez:
- éxito: el parcial desapareció y existe el archivo final;
- cancelada: el parcial desapareció y no hay archivo final;
- estancada (error): el parcial sigue ahí pero no crece desde hace `estancada_s` (se avisa una vez; si
  luego termina, también se anuncia el final).
Solo lee nombres y tamaños; no abre ni borra archivos.
"""
import os
import time
from pathlib import Path

from core.monitores import Incidente

SUFIJOS = (".part", ".crdownload", ".aria2", ".download", ".opdownload")


def _listar(carpetas):
    """{ruta del parcial: tamaño}. Una carpeta ilegible se ignora."""
    filas = {}
    for c in carpetas:
        try:
            for e in os.scandir(os.path.expanduser(c)):
                if e.is_file(follow_symlinks=False) and e.name.endswith(SUFIJOS):
                    filas[e.path] = e.stat().st_size
        except OSError:
            continue
    return filas


def _final(ruta):
    for s in SUFIJOS:
        if ruta.endswith(s):
            return ruta[: -len(s)]
    return ruta


class MonitorDescargas:
    origen = "descargas"

    def __init__(self, carpetas=("~/Descargas", "~/Downloads"), estancada_s=120.0, listar=_listar,
                 existe=os.path.exists, reloj=time.monotonic):
        self.carpetas, self.estancada_s = tuple(carpetas), estancada_s
        self._listar, self._existe, self._reloj = listar, existe, reloj
        self._vistas = {}                      # parcial → {"tam", "creció" (instante), "estancada" (avisada)}

    def muestrear(self):
        try:
            ahora = self._listar(self.carpetas)
        except OSError:
            return []
        t, incidentes = self._reloj(), []
        for ruta, tam in ahora.items():
            v = self._vistas.setdefault(ruta, {"tam": tam, "creció": t, "estancada": False})
            if tam != v["tam"]:
                v.update(tam=tam, creció=t, estancada=False)
            elif not v["estancada"] and t - v["creció"] >= self.estancada_s:
                v["estancada"] = True
                nombre = Path(_final(ruta)).name
                incidentes.append(Incidente("descargas", f"descarga:{ruta}", "aviso",
                                            f"La descarga de {nombre} lleva un rato sin avanzar.",
                                            "", {"resultado": "estancada", "archivo": nombre}))
        for ruta in [r for r in self._vistas if r not in ahora]:
            v = self._vistas.pop(ruta)
            final = _final(ruta)
            nombre = Path(final).name
            if self._existe(final):
                incidentes.append(Incidente("descargas", f"descarga:{ruta}", "recuperado",
                                            f"Terminó la descarga de {nombre}.", "",
                                            {"resultado": "exito", "archivo": nombre, "tam": v["tam"]}))
            else:
                incidentes.append(Incidente("descargas", f"descarga:{ruta}", "aviso",
                                            f"Se canceló la descarga de {nombre}.", "",
                                            {"resultado": "cancelada", "archivo": nombre}))
        return incidentes

    def eventos(self, incidentes):
        """Para G07: [(evento, id_evento)] de las descargas que terminaron bien; el id evita repetir tras reiniciar."""
        return [("descarga_termino", i.clave) for i in incidentes if i.detalle.get("resultado") == "exito"]
