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
