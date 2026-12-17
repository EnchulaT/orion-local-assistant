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


# ---- H06: música o vídeo, y si conviene hablar ----------------------------------------------------
# Reproductores que solo hacen música: aunque haya otra ventana maximizada, no es vídeo.
SOLO_MUSICA = {"spotify", "rhythmbox", "strawberry", "clementine", "amarok", "audacious", "mpd", "mopidy",
               "deadbeef", "lollypop", "elisa", "cmus", "ncspot", "spotifyd", "youtube-music"}


def _plegar_clase(c):
    return re.sub(r"[^a-z0-9]", "", (c or "").lower())


def _ventana_es_de(sesion, clase_activa):
    """¿La ventana activa es del mismo programa que la sesión? («chromium» ↔ «Chromium»,
    «google-chrome» ↔ sesión «chrome»)."""
    a, b = _plegar_clase(clase_activa), _plegar_clase(sesion.app)
    return bool(a and b and (a == b or a.endswith(b) or b.endswith(a) or a in b or b in a))


@dataclass
class Situacion:
    tipo: str                 # ninguno | musica | video | pausa
    pantalla_completa: bool
    sesion: Sesion | None = None

    @property
    def hablar(self):
        """¿La voz puede interrumpir? No durante un vídeo ni con pantalla completa (juego, película,
        presentación): ahí solo sale la notificación y la voz espera."""
        return self.tipo != "video" and not self.pantalla_completa


def situacion(lista, ventana_activa=("", ""), pantalla_completa=False):
    """Cruza sesiones, ventana activa y pantalla completa.
    - nada suena, pero hay sesión pausada → «pausa» (se puede hablar);
    - suena un reproductor solo de música → «musica», aunque haya otra ventana maximizada;
    - suena un navegador/VLC/mpv: «video» si su ventana es la activa; si está en segundo plano → «musica»."""
    clase, _titulo = ventana_activa
    sonando = [s for s in lista if s.sonando]
    if not sonando:
        pausas = [s for s in lista if s.estado == "pausado"]
        return Situacion("pausa" if pausas else "ninguno", pantalla_completa, pausas[0] if pausas else None)
    for s in sonando:
        if _plegar_clase(s.app) in SOLO_MUSICA:
            continue
        if _ventana_es_de(s, clase):
            return Situacion("video", pantalla_completa, s)
    return Situacion("musica", pantalla_completa, sonando[0])


def voz_disponible_de(presencia, gdbus=_gdbus):
    """Función `() -> bool` para el vigilante (D4): consulta la ventana activa de `Presencia` y las sesiones."""
    def disponible():
        return situacion(sesiones(gdbus), presencia.ventana, presencia.pantalla_completa).hablar
    return disponible
