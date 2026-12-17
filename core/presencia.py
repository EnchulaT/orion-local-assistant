"""¿Estás frente al computador? Para que un recordatorio no se diga a una silla vacía.

Con Hyprland: hay actividad si se movió el mouse o cambió la ventana activa (o su título), o si le
hablaste a BMO. Una ventana a pantalla completa (un video) cuenta como presencia aunque no toques
nada. Sin Hyprland (no hay `hyprctl`) siempre se asume que estás.
"""
import json
import shutil
import subprocess
import time


def _hyprctl(*args):
    try:
        return subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


class Presencia:
    def __init__(self, ausente_tras_s=300, reloj=time.monotonic, leer=_hyprctl):
        self.ausente_tras_s = ausente_tras_s
        self._reloj = reloj
        self._leer = leer
        self.disponible = shutil.which("hyprctl") is not None if leer is _hyprctl else True
        self._ultima_actividad = reloj()
        self._huella = None
        self.ventana = ("", "")          # (clase, título) de la ventana activa
        self._pantalla_completa = False

    @property
    def pantalla_completa(self):
        return self._pantalla_completa

    def marcar_actividad(self):
        self._ultima_actividad = self._reloj()

    def actualizar(self):
        """Lee mouse y ventana activa; si algo cambió, hubo actividad. Llamar cada pocos segundos."""
        if not self.disponible:
            return
        cursor = self._leer("cursorpos").strip()
        try:
            v = json.loads(self._leer("activewindow", "-j") or "{}")
        except ValueError:
            v = {}
        self.ventana = (v.get("class") or "", v.get("title") or "")
        self._pantalla_completa = bool(v.get("fullscreen"))
        huella = (cursor, self.ventana)
        if huella != self._huella:
            if self._huella is not None:
                self.marcar_actividad()
            self._huella = huella

    def presente(self):
        if not self.disponible or self._pantalla_completa:
            return True
        return self._reloj() - self._ultima_actividad < self.ausente_tras_s

    def ausente_hace_s(self):
        return max(0.0, self._reloj() - self._ultima_actividad)
