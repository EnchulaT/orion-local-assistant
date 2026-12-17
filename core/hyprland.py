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


# ---- H03: localizar aplicaciones abiertas -------------------------------------------------------
import re
import unicodedata


@dataclass
class Ventana:
    direccion: str        # «0x…»: lo único estable de una ventana (el título cambia, la clase casi nunca)
    clase: str
    titulo: str
    espacio: int | None
    pid: int | None = None
    enfocada: bool = False


def _plegar(texto):
    sin = "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9. ]", " ", sin)).strip()


def ventanas(leer=_hyprctl):
    """Ventanas abiertas (`hyprctl clients -j`), la enfocada primero marcada. [] sin Hyprland."""
    if not hay_hyprland(leer):
        return []
    activa = _json(leer("activewindow", "-j"), {}).get("address")
    lista = []
    for c in _json(leer("clients", "-j"), []):
        if not isinstance(c, dict) or not c.get("address") or c.get("mapped") is False:
            continue
        espacio = (c.get("workspace") or {}).get("id")
        lista.append(Ventana(str(c["address"]), c.get("class") or "", c.get("title") or "",
                             espacio if isinstance(espacio, int) else None, c.get("pid"),
                             c["address"] == activa))
    return lista


def nombres_de_clase(clase):
    """Formas en que una clase puede llamarse: «org.gnome.Calculator» → {«org.gnome.calculator», «calculator»}."""
    c = _plegar(clase)
    return {c, c.split(".")[-1]} - {""}


def buscar_ventanas(nombres, lista):
    """Ventanas de la app con esos nombres (ids de .desktop, nombre visible…). Se identifican por CLASE
    —el título cambia con la pestaña o el documento—; el título solo vale si ninguna clase coincide, y
    entonces como palabra completa. Varias instancias → todas, la enfocada primero."""
    qs = {_plegar(n) for n in nombres if n}
    qs |= {q.split(".")[-1] for q in qs}
    qs.discard("")
    por_clase = [v for v in lista if nombres_de_clase(v.clase) & qs]
    if por_clase:
        hallazgos = por_clase
    else:
        hallazgos = [v for v in lista
                     if any(re.search(rf"\b{re.escape(q)}\b", _plegar(v.titulo)) for q in qs if len(q) > 2)]
    return sorted(hallazgos, key=lambda v: (not v.enfocada, v.espacio or 0))


# ---- H04: enfocar y mover ventanas --------------------------------------------------------------
def _ventana(direccion, leer):
    return next((v for v in ventanas(leer) if v.direccion == direccion), None)


def enfocar(direccion, leer=_hyprctl, despachar=_despachar):
    """Enfoca la ventana con esa dirección y comprueba que quedó activa. → (estado, mensaje); estado ∈
    {"ok", "ya_activa", "cerrada", "fallo"}. «cerrada»: la cerraron entre elegirla y actuar."""
    v = _ventana(direccion, leer)
    if v is None:
        return "cerrada", "Esa ventana ya se cerró."
    if v.enfocada:
        return "ya_activa", "Ya está al frente."
    despachar("focuswindow", f"address:{direccion}")
    despues = _ventana(direccion, leer)
    if despues is None:
        return "cerrada", "La ventana se cerró mientras la enfocaba."
    return ("ok", "Listo.") if despues.enfocada else ("fallo", "No pude ponerla al frente.")


def mover(direccion, espacio, leer=_hyprctl, despachar=_despachar):
    """Mueve la ventana al espacio `espacio` (sin seguirla) y comprueba dónde quedó. Mismos estados que
    `enfocar` más «invalido»."""
    try:
        n = int(espacio)
    except (TypeError, ValueError):
        return "invalido", "No entendí a qué escritorio moverla."
    if not 1 <= n <= MAX_ESPACIO:
        return "invalido", f"Solo tengo escritorios del 1 al {MAX_ESPACIO}."
    v = _ventana(direccion, leer)
    if v is None:
        return "cerrada", "Esa ventana ya se cerró."
    if v.espacio == n:
        return "ya_activa", f"Ya está en el escritorio {n}."
    despachar("movetoworkspacesilent", f"{n},address:{direccion}")
    despues = _ventana(direccion, leer)
    if despues is None:
        return "cerrada", "La ventana se cerró mientras la movía."
    return ("ok", f"Listo, la moví al escritorio {n}.") if despues.espacio == n else \
        ("fallo", "No pude moverla.")
