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
    """Devuelve el trigger para que el pipeline capture un cuadro de la cámara y consulte a Moondream."""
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
