"""Hyprland por `hyprctl -j`: espacios de trabajo, ventanas y (H02–H04) acciones sobre ellos.

Todo recibe `leer(*args) -> str` para probar con respuestas simuladas; sin Hyprland (no hay `hyprctl` o
la sesión no responde) las consultas devuelven un estado «no disponible» en vez de lanzar.
"""
import json
import shutil
import subprocess
from dataclasses import dataclass, field


def _hyprctl(*args):
    try:
        return subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def hay_hyprland(leer=_hyprctl):
    if leer is _hyprctl and not shutil.which("hyprctl"):
        return False
    return True


def _json(texto, defecto):
    try:
        dato = json.loads(texto) if texto and texto.strip() else defecto
    except ValueError:
        return defecto
    return dato if isinstance(dato, type(defecto)) else defecto


@dataclass
class Espacio:
    id: int
    nombre: str
    monitor: str
    ventanas: int
    activo: bool = False        # el espacio que se ve en su monitor
    enfocado: bool = False      # el del monitor con el foco


@dataclass
class EstadoEspacios:
    disponible: bool = False
    espacios: list = field(default_factory=list)
    activo: int | None = None   # id del espacio enfocado

    def por_id(self, n):
        return next((e for e in self.espacios if e.id == n), None)


def estado_espacios(leer=_hyprctl):
    """Espacios de trabajo y cuál está enfocado, leyendo `workspaces -j` y `monitors -j`."""
    if not hay_hyprland(leer):
        return EstadoEspacios()
    ws = _json(leer("workspaces", "-j"), [])
    if not ws:
        return EstadoEspacios()
    monitores = _json(leer("monitors", "-j"), [])
    visibles = {}   # monitor → id del espacio que muestra
    enfocado = None
    for m in monitores:
        espacio = (m.get("activeWorkspace") or {}).get("id")
        visibles[m.get("name", "")] = espacio
        if m.get("focused"):
            enfocado = espacio
    if enfocado is None and monitores:
        enfocado = next(iter(visibles.values()), None)
    lista = []
    for w in ws:
        if not isinstance(w, dict) or "id" not in w:
            continue
        mon = w.get("monitor", "")
        lista.append(Espacio(int(w["id"]), str(w.get("name", w["id"])), mon, int(w.get("windows", 0)),
                             activo=visibles.get(mon) == w["id"], enfocado=w["id"] == enfocado))
    lista.sort(key=lambda e: e.id)
    return EstadoEspacios(True, lista, enfocado)


# ---- H02: cambiar de espacio de trabajo ----------------------------------------------------------
MAX_ESPACIO = 10


def _despachar(*args):
    try:
        r = subprocess.run(["hyprctl", "dispatch", *args], capture_output=True, text=True, timeout=2)
        return r.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def ir_a_espacio(destino, leer=_hyprctl, despachar=_despachar):
    """Pasa al espacio `destino` y vuelve a consultar. → (estado, mensaje); estado ∈
    {"ok", "ya_activo", "invalido", "sin_hyprland", "fallo"}."""
    try:
        n = int(destino)
    except (TypeError, ValueError):
        return "invalido", "No entendí a qué escritorio ir."
    if not 1 <= n <= MAX_ESPACIO:
        return "invalido", f"Solo tengo escritorios del 1 al {MAX_ESPACIO}."
    antes = estado_espacios(leer)
    if not antes.disponible:
        return "sin_hyprland", "No puedo cambiar de escritorio: Hyprland no responde."
    if antes.activo == n:
        return "ya_activo", f"Ya estás en el escritorio {n}."
    despachar("workspace", str(n))
    despues = estado_espacios(leer)
    if despues.disponible and despues.activo == n:
        return "ok", f"Listo, escritorio {n}."
    return "fallo", f"No pude pasar al escritorio {n}."
