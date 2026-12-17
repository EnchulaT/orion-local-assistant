"""Tools de ejemplo con @tool. Copia este archivo como plantilla.

Cualquier .py en esta carpeta (que no empiece con "_") se carga solo al
arrancar BMO: no hay que registrar nada en otro lado. Prueba tus frases sin
micrófono con:  python check_tools.py
"""
import webbrowser

from tools import tool


@tool(
    descripcion="Abre la página de la Univalle",
    frases=["abre univalle", "abre la página de la univalle"],
)
def abrir_univalle():
    from core import red
    if not red.hay_internet():
        return red.MENSAJE
    webbrowser.open("https://campusvirtual.univalle.edu.co/moodle/login/index.php?loginredirect=1")
    return "Listo, abrí la página del campus de Univalle."
