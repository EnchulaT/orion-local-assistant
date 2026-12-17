"""Monitores ligeros de Orión (G10–G13…): leen un dato local cada pocos segundos, sin llamar al modelo.

Cada monitor es una clase con `muestrear() -> [Incidente]` y estado propio. Reglas comunes:
- un pico aislado no cuenta: hace falta que la condición dure `sostener` muestras seguidas;
- un incidente se avisa UNA vez y se rearma solo tras `recuperar` muestras buenas (avisa «recuperado»);
- solo PROPONEN (cerrar un proceso, liberar espacio): nunca cierran ni borran nada. Actuar exige
  petición y autorización del usuario (niveles de autonomía de la guía, sección G).
Todos reciben su lectura como función inyectable para probar sin tocar el sistema.
"""
import subprocess
from dataclasses import dataclass, field

# Procesos que ni se proponen: cerrarlos tumba la sesión o el sonido.
PROTEGIDOS = {"systemd", "hyprland", "pipewire", "wireplumber", "pipewire-pulse", "dbus-daemon", "xdg-desktop-por",
              "quickshell", "login", "sshd", "NetworkManager", "init", "kthreadd", "Xwayland"}


@dataclass
class Incidente:
    origen: str                  # «ram», «disco», «cpu», «red»…
    clave: str                   # identifica el incidente para no repetirlo («ram», «disco:/home»)
    nivel: str                   # aviso | critico | recuperado
    mensaje: str
    propuesta: str = ""          # lo que se PODRÍA hacer; vacío si no hay nada que proponer
    detalle: dict = field(default_factory=dict)


class Sostenido:
    """Histéresis por conteo: `paso(malo)` → «inicio» tras `sostener` malas seguidas, «fin» tras `recuperar`
    buenas seguidas con el incidente activo, y None el resto del tiempo."""
    def __init__(self, sostener=3, recuperar=2):
        self.sostener, self.recuperar = max(1, sostener), max(1, recuperar)
        self.activo = False
        self._malas = self._buenas = 0

    def paso(self, malo):
        if malo:
            self._malas, self._buenas = self._malas + 1, 0
            if not self.activo and self._malas >= self.sostener:
                self.activo = True
                return "inicio"
        else:
            self._buenas, self._malas = self._buenas + 1, 0
            if self.activo and self._buenas >= self.recuperar:
                self.activo = False
                return "fin"
        return None


def _gb(n):
    return f"{n / 2**30:.1f} GB"


def _leer_meminfo():
    datos = {}
    with open("/proc/meminfo") as f:
        for linea in f:
            clave, valor = linea.split(":", 1)
            datos[clave] = int(valor.split()[0]) * 1024
    return datos


def _leer_procesos(orden="rss", n=5):
    """[(nombre, pid, rss_bytes, %cpu)] de los mayores. [] si ps falla."""
    try:
        salida = subprocess.run(["ps", "-eo", "pid,comm,rss,%cpu", f"--sort=-{orden}"], capture_output=True,
                                text=True, timeout=3).stdout.splitlines()[1:]
    except (OSError, subprocess.SubprocessError):
        return []
    filas = []
    for linea in salida:
        p = linea.split(None, 3)
        if len(p) == 4:
            try:
                filas.append((p[1], int(p[0]), int(p[2]) * 1024, float(p[3].replace(",", "."))))
            except ValueError:
                continue
    return filas[:n]


class MonitorRAM:
    """G10: presión sostenida de memoria. Identifica los procesos que más pesan y solo propone intervenir."""
    origen = "ram"

    def __init__(self, umbral_pct=90.0, sostener=3, recuperar=2, leer=_leer_meminfo, procesos=_leer_procesos):
        self.umbral_pct = umbral_pct
        self._estado = Sostenido(sostener, recuperar)
        self._leer, self._procesos = leer, procesos

    def muestrear(self):
        try:
            m = self._leer()
            total, libre = m["MemTotal"], m["MemAvailable"]
        except (OSError, KeyError, ValueError):
            return []                                       # sin dato no hay incidente (ni recuperación)
        pct = 100 * (total - libre) / max(total, 1)
        swap = m.get("SwapTotal", 0) - m.get("SwapFree", 0)
        paso = self._estado.paso(pct >= self.umbral_pct)
        if paso == "inicio":
            top = [f for f in self._procesos("rss", 8) if f[0] not in PROTEGIDOS][:3]
            quienes = ", ".join(f"{n} ({_gb(r)})" for n, _p, r, _c in top)
            msg = (f"La memoria lleva un rato al {pct:.0f}% ({_gb(libre)} libres)"
                   + (f"; swap en uso {_gb(swap)}" if swap > 2**28 else "") + "."
                   + (f" Lo que más pesa: {quienes}." if quienes else ""))
            propuesta = f"¿Quieres que cierre {top[0][0]}?" if top else ""
            return [Incidente("ram", "ram", "critico" if pct >= 97 else "aviso", msg, propuesta,
                              {"pct": round(pct, 1), "procesos": [(n, p) for n, p, _r, _c in top]})]
        if paso == "fin":
            return [Incidente("ram", "ram", "recuperado", f"La memoria se normalizó: {pct:.0f}% en uso.")]
        return []
