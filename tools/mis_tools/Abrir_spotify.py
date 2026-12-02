import subprocess
from tools import tool

@tool(
    descripcion="Abre la aplicación de música Spotify",
    frases=["abre spotify", "reproduce música en spotify", "pon spotify"],
)
def abrir_spotify():
    try:
        # Lanza el ejecutable nativo de tu PATH en segundo plano
        subprocess.Popen(["spotify"])
        return "Listo, abrí Spotify."
    except Exception as e:
        return f"Hubo un error al intentar abrir Spotify: {e}"
