import subprocess
from tools import tool

@tool(
    descripcion="Abre el cliente de Roblox (Sober)",
    frases=["abre roblox", "abre roblox porfavor", "abrir sober"],
)
def abrir_roblox():
    try:
        # Ejecuta el comando de Flatpak sin bloquear tu script de Python
        subprocess.Popen(["flatpak", "run", "org.vinegarhq.Sober"])
        return "Listo, abrí Sober para jugar a Roblox."
    except Exception as e:
        return f"Hubo un error al intentar abrir Sober: {e}"
