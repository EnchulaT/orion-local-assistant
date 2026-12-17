"""«Ve al escritorio tres»: cambia de espacio de trabajo de Hyprland (H02, `core/hyprland.py`)."""
from core import hyprland
from core.numeros_habla import numero
from tools.registry import register_tool


def handle_cambiar_escritorio(args=None, context=None):
    n = numero(str((args or {}).get("numero", "")).strip())
    return "SAY::" + hyprland.ir_a_espacio(n)[1]


register_tool(
    "cambiar_escritorio",
    {"type": "function", "function": {
        "name": "cambiar_escritorio",
        "description": "Switches to a numbered workspace (virtual desktop) of the computer.",
        "parameters": {"type": "object", "properties": {
            "numero": {"type": "string", "description": "Workspace number, e.g. 3 or 'tres'."}},
            "required": ["numero"]}}},
    handle_cambiar_escritorio,
    aliases=["ir_a_escritorio", "cambiar_workspace", "switch_workspace"],
    patterns=[r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel)\W+)*(?:(?:por\s+favor|puedes|podr[ií]as)\s+)?"
              r"(?:ve|ir|vete|pasa|c[aá]mbiame|cambia|l[eé]vame|ll[eé]vame|mu[eé]vete)\s+(?:al?|de)?\s*"
              r"(?:escritorio|espacio\s+de\s+trabajo|workspace)\s+(?:n[uú]mero\s+)?(?P<numero>\w+)\W*$"],
)


# ---- H04: enfocar y mover ventanas ----
def _elegir(app):
    """La ventana de la app pedida (la enfocada primero) o (None, mensaje)."""
    from tools.apps import _apps, buscar, limpiar_pedido
    pedido = limpiar_pedido(app or "")
    if not pedido:
        return None, "¿Cuál aplicación?"
    ap = buscar(pedido, _apps())
    nombres = {pedido} | ({ap[0], ap[1], *ap[2]} if ap else set())
    v = hyprland.buscar_ventanas(nombres, hyprland.ventanas())
    if not v:
        return None, f"No veo abierto {pedido}."
    return v[0], None


def handle_enfocar_app(args=None, context=None):
    v, error = _elegir((args or {}).get("app"))
    return "SAY::" + (error or hyprland.enfocar(v.direccion)[1])


def handle_mover_app(args=None, context=None):
    a = args or {}
    n = numero(str(a.get("escritorio", "")).strip())
    v, error = _elegir(a.get("app"))
    return "SAY::" + (error or hyprland.mover(v.direccion, n)[1])


_PRE = (r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel)\W+)*(?:(?:por\s+favor|puedes|podr[ií]as)\s+)?")
register_tool(
    "enfocar_app",
    {"type": "function", "function": {
        "name": "enfocar_app",
        "description": "Brings an already open application window to the front.",
        "parameters": {"type": "object", "properties": {
            "app": {"type": "string", "description": "Name of the open application."}}, "required": ["app"]}}},
    handle_enfocar_app,
    aliases=["focus_app", "enfocar_ventana", "traer_al_frente"],
    patterns=[_PRE + r"(?:enfoca|enf[oó]came|tr[aá]eme\s+al\s+frente|ponme\s+al\s+frente|mu[eé]strame|c[aá]mbiate\s+a)"
              r"\s+(?:la\s+ventana\s+de\s+)?(?P<app>[^?¿!¡]+?)\W*$"],
)
register_tool(
    "mover_app",
    {"type": "function", "function": {
        "name": "mover_app",
        "description": "Moves an open application window to another numbered workspace.",
        "parameters": {"type": "object", "properties": {
            "app": {"type": "string", "description": "Name of the open application."},
            "escritorio": {"type": "string", "description": "Destination workspace number."}},
            "required": ["app", "escritorio"]}}},
    handle_mover_app,
    aliases=["move_app", "mover_ventana"],
    patterns=[_PRE + r"(?:mueve|pasa|manda|lleva|ll[eé]va)\s+(?:la\s+ventana\s+de\s+)?(?P<app>[^?¿!¡]+?)\s+al?\s+"
              r"(?:escritorio|espacio\s+de\s+trabajo|workspace)\s+(?:n[uú]mero\s+)?(?P<escritorio>\w+)\W*$"],
)
