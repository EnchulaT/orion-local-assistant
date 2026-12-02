import subprocess
from tools import tool

@tool(
    descripcion="Abre la aplicación web de WhatsApp en una ventana independiente",
    frases=["abre whatsapp", "abrir whatsapp", "pon whatsapp por favor"],
)
def abrir_whatsapp():
    try:
        # Pasamos el comando y la URL por separado en la lista
        subprocess.Popen(["omarchy-launch-webapp", "https://web.whatsapp.com/"])
        return "Listo, abrí tu WhatsApp web."
    except Exception as e:
        return f"Hubo un error al intentar abrir WhatsApp: {e}"
