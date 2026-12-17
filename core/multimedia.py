"""Qué se está reproduciendo en el computador: sesiones MPRIS (Spotify, navegadores, VLC…) por `gdbus`.

H05 lista las sesiones con su estado; H06 (más abajo) las cruza con la ventana activa para decir si es
música o vídeo y si conviene avisar. `gdbus(*args) -> str` es inyectable para probar sin D-Bus.
"""
import re
import subprocess
from dataclasses import dataclass

PREFIJO = "org.mpris.MediaPlayer2."


def _gdbus(*args):
    try:
        r = subprocess.run(["gdbus", "call", "--session", *args], capture_output=True, text=True, timeout=2)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


@dataclass
class Sesion:
    bus: str            # org.mpris.MediaPlayer2.spotify
    app: str            # spotify, chromium, vlc… (sin el sufijo .instanceNNN)
    estado: str         # reproduciendo | pausado | detenido
    titulo: str = ""
    artista: str = ""

    @property
    def sonando(self):
        return self.estado == "reproduciendo"


_ESTADOS = {"Playing": "reproduciendo", "Paused": "pausado", "Stopped": "detenido"}
_CADENA = r"<'((?:[^'\\]|\\.)*)'>"


def _desescapar(t):
    return re.sub(r"\\(.)", r"\1", t)


def _propiedad(gdbus, bus, nombre):
    return gdbus("--dest", bus, "--object-path", "/org/mpris/MediaPlayer2", "--method",
                 "org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player", nombre)


def sesiones(gdbus=_gdbus):
    """Sesiones multimedia abiertas, las que suenan primero. [] sin D-Bus o sin reproductores."""
    nombres = gdbus("--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus", "--method",
                    "org.freedesktop.DBus.ListNames")
    lista = []
    for bus in dict.fromkeys(re.findall(r"'(org\.mpris\.MediaPlayer2\.[^']+)'", nombres or "")):
        estado = re.search(r"'(\w+)'", _propiedad(gdbus, bus, "PlaybackStatus") or "")
        estado = _ESTADOS.get(estado.group(1) if estado else "", "detenido")
        meta = _propiedad(gdbus, bus, "Metadata") or ""
        t = re.search(r"'xesam:title': " + _CADENA, meta)
        a = re.search(r"'xesam:artist': <\['((?:[^'\\]|\\.)*)'", meta)
        app = re.sub(r"\.instance\d+$", "", bus[len(PREFIJO):])
        lista.append(Sesion(bus, app, estado, _desescapar(t.group(1)) if t else "",
                            _desescapar(a.group(1)) if a else ""))
    return sorted(lista, key=lambda s: (not s.sonando, s.estado != "pausado"))


def reproduciendo(gdbus=_gdbus):
    """Solo las que están sonando."""
    return [s for s in sesiones(gdbus) if s.sonando]
