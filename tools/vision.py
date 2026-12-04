"""Herramientas de visión y cámara para be-more-agent."""
from tools.registry import register_tool

CAPTURE_IMAGE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "capture_image",
        "description": "Take a photo with the camera to see what is currently in front of you.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

def handle_capture_image(args=None, context=None):
    """Devuelve el trigger para que el pipeline capture un cuadro de la cámara y consulte al modelo de visión."""
    return "IMAGE_CAPTURE_TRIGGERED"

register_tool(
    "capture_image",
    CAPTURE_IMAGE_SCHEMA,
    handle_capture_image,
    aliases=[
        "look", "see", "photo", "picture", "camera", "watch",
        "take_photo", "snap", "look_around", "vision", "check_camera"
    ]
)


# --- Ver la pantalla ---
# Preguntas sobre lo que hay en pantalla: «¿qué hay en mi pantalla?», «lee lo que dice la pantalla»,
# «ayúdame con este error de la pantalla». No: «quítate de la pantalla» (tools/ventana_bmo.py).
VER_PANTALLA_PATRONES = [
    r"\b(?:en|de)\s+(?:mi|la|esta)\s+pantalla\b.*",
    r"\b(?:mira|lee|ves|revisa|observa|analiza|m[ií]rame)\s+(?:mi|la|esta)\s+pantalla\b.*",
    r"\bqu[eé]\s+(?:estoy|est[aá]s)\s+viendo\b.*",
    r"\bqu[eé]\s+(?:dice|hay|sale)\s+(?:en\s+)?(?:mi|la|esta)\s+pantalla\b.*",
    r"\bl[eé]e(?:me)?\b.*\bpantalla\b.*",
    r"\bmira\s+(?:esto|lo\s+que\s+tengo\s+abierto)\b.*",
]


def handle_ver_pantalla(args=None, context=None):
    """Devuelve el trigger para que el pipeline capture la pantalla y consulte al modelo de visión."""
    return "SCREEN_CAPTURE_TRIGGERED"


register_tool(
    "ver_pantalla",
    {"type": "function", "function": {
        "name": "ver_pantalla",
        "description": "Look at the user's computer screen to answer a question about what is on it.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    handle_ver_pantalla,
    aliases=["screenshot", "screen", "look_at_screen", "pantalla", "captura_pantalla", "see_screen"],
    patterns=VER_PANTALLA_PATRONES,
    frase_entera=True,
)
