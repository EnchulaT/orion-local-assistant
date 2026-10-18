"""Herramientas de telefonía y mensajería (WhatsApp / SMS) para be-more-agent."""
from tools.registry import register_tool

CHECK_WHATSAPP_SCHEMA = {
    "type": "function",
    "function": {
        "name": "check_whatsapp",
        "description": (
            "Check recent WhatsApp messages forwarded from the phone. "
            "Use when the user asks if they have new messages, or what "
            "someone wrote them on WhatsApp."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "sender": {
                    "type": "string",
                    "description": "Optional: filter to messages from this person only.",
                }
            },
            "required": [],
        },
    },
}

SEND_WHATSAPP_SCHEMA = {
    "type": "function",
    "function": {
        "name": "send_whatsapp",
        "description": (
            "Open a WhatsApp chat on the user's phone with a message "
            "pre-typed, ready to send. The user still has to tap send "
            "on their phone -- this does NOT send automatically."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "contact": {
                    "type": "string",
                    "description": "Contact name (must be configured in whatsapp_contacts) or a raw phone number with country code.",
                },
                "message": {
                    "type": "string",
                    "description": "The message text to pre-fill.",
                },
            },
            "required": ["contact", "message"],
        },
    },
}

def handle_check_whatsapp(args=None, context=None):
    """Stub seguro para consultar WhatsApp sin romper la ejecución."""
    args = args or {}
    sender = args.get("sender")
    target = f" de {sender}" if sender else ""
    return f"WHATSAPP_RESULT::La consulta de mensajes de WhatsApp{target} todavía no está conectada con el teléfono."

def handle_send_whatsapp(args=None, context=None):
    """Stub seguro para enviar WhatsApp sin romper la ejecución."""
    args = args or {}
    contact = args.get("contact", "el contacto")
    return f"WHATSAPP_RESULT::El envío de WhatsApp a {contact} no está disponible actualmente."

register_tool(
    "check_whatsapp",
    CHECK_WHATSAPP_SCHEMA,
    handle_check_whatsapp,
    aliases=["whatsapp", "check_messages", "read_whatsapp", "mensajes", "nuevos_mensajes"]
)

register_tool(
    "send_whatsapp",
    SEND_WHATSAPP_SCHEMA,
    handle_send_whatsapp,
    aliases=["send_message", "write_whatsapp", "mandar_mensaje", "escribir_whatsapp"]
)
