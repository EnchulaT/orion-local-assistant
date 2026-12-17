"""«Abre Discord», «abre la calculadora», «abre el navegador»: cualquier aplicación instalada.

Lee los accesos directos (.desktop) del sistema, de tu usuario y de Flatpak, y busca por nombre,
nombre genérico («Navegador web») y palabras clave, en español y en inglés. La abre con
`gtk-launch` (lo mismo que el menú de aplicaciones). Los tools con frases propias («abre
youtube», «abre spotify», «abre netflix en la tele») ganan por ser más específicos.
"""
import configparser
import difflib
import glob
import os
import re
import shutil
import subprocess
import unicodedata

from core import hyprland
from tools.registry import register_tool

CARPETAS = [
    "/usr/share/applications", "/usr/local/share/applications",
    os.path.expanduser("~/.local/share/applications"),
    "/var/lib/flatpak/exports/share/applications",
    os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
]
_cache = {"apps": None}


def _plegar(texto):
    sin = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", sin)).strip()


def indexar(carpetas=CARPETAS):
    """[(id, nombre visible, {nombres plegados}, {palabras clave plegadas})]. Una carpeta posterior
    (la de tu usuario) reemplaza a la del sistema con el mismo id."""
    apps = {}
    for carpeta in carpetas:
        for ruta in glob.glob(os.path.join(carpeta, "*.desktop")):
            p = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                p.read(ruta, encoding="utf-8")
                e = p["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            if e.get("Type") != "Application" or e.get("NoDisplay") == "true" or e.get("Hidden") == "true":
                continue
            ident = os.path.basename(ruta)[: -len(".desktop")]
            nombre = e.get("Name[es]") or e.get("Name") or ident
            nombres = {_plegar(x) for x in (e.get("Name"), e.get("Name[es]"), e.get("GenericName"),
                                            e.get("GenericName[es]"), ident.split(".")[-1]) if x}
            claves = {_plegar(k) for campo in ("Keywords", "Keywords[es]") for k in (e.get(campo) or "").split(";")
                      if k.strip()}
            apps[ident] = (ident, nombre, nombres, claves)
    return list(apps.values())


def buscar(nombre, apps):
    """La app que mejor coincide con lo dicho, o None."""
    q = _plegar(nombre)
    if not q:
        return None
    palabra = re.compile(rf"\b{re.escape(q)}\b")
    for prueba in (lambda n, c: q in n,                                   # nombre exacto
                   lambda n, c: any(palabra.search(x) for x in n),        # «chrome» en «google chrome»
                   lambda n, c: any(x.startswith(q) or q.startswith(x) and len(x) > 3 for x in n),
                   lambda n, c: q in c):                                  # palabra clave
        hits = [a for a in apps if prueba(a[2], a[3])]
        if hits:
            return min(hits, key=lambda a: len(a[1]))
    todos = {x: a for a in apps for x in a[2]}
    cerca = difflib.get_close_matches(q, list(todos), n=1, cutoff=0.75)
    return todos[cerca[0]] if cerca else None


def _apps():
    if _cache["apps"] is None:
        _cache["apps"] = indexar()
    return _cache["apps"]


# Páginas que se piden como si fueran apps: «abre Google» abría Google Maps (el .desktop más corto
# con «google» en el nombre).
SITIOS = {"google": "https://www.google.com", "gmail": "https://mail.google.com", "google drive": "https://drive.google.com",
          "drive": "https://drive.google.com", "chat gpt": "https://chatgpt.com", "chatgpt": "https://chatgpt.com",
          "gemini": "https://gemini.google.com", "github": "https://github.com", "wikipedia": "https://es.wikipedia.org"}
# Nombres mal transcritos → el que hay que buscar («Cloud Code» es Claude: la app de escritorio trae Claude Code).
ALIAS = {"cloud code": "claude", "clod code": "claude", "claude code": "claude", "cloud": "claude", "clod": "claude"}
_CORTESIA = re.compile(r"\b(?:por\s+fa(?:vor)?|porfa(?:vor)?|porfis|please)\b", re.I)


def limpiar_pedido(pedido):
    """«por favor Google» → «Google»; «me Discord» → «Discord»; «el programa de dibujo» → «de dibujo»."""
    pedido = _CORTESIA.sub(" ", pedido or "")
    pedido = re.sub(r"^\W*(?:me|nos|ma)\s+", "", pedido.strip(" ,.;:!?¿¡"), flags=re.I)   # «abrir Ma Discord» = ábreme
    pedido = re.sub(r"^(?:el|la|los|las|mi)\s+(?:programa|aplicaci[oó]n|app)?\s*", "", pedido, flags=re.I)
    return " ".join(pedido.split()).strip(" ,.;:!?¿¡")


def handle_abrir_app(args=None, context=None):
    pedido = limpiar_pedido((args or {}).get("app") or "")
    plano = _plegar(pedido)
    if plano in SITIOS:
        import webbrowser
        from core import red
        if not red.hay_internet():
            return "SAY::" + red.MENSAJE
        webbrowser.open(SITIOS[plano])
        return f"SAY::Listo, abrí {pedido} en el navegador."
    app = buscar(ALIAS.get(plano, pedido), _apps())
    if app is None:
        _cache["apps"] = None                     # quizá la instalaste hace poco: se relee la próxima vez
        return f"SAY::No encontré ninguna aplicación que se llame {pedido}."
    abiertas = hyprland.buscar_ventanas({app[0], app[1], *app[2]}, hyprland.ventanas())
    if abiertas:                                  # H03: no se abre una segunda copia
        donde = f" en el escritorio {abiertas[0].espacio}" if abiertas[0].espacio else ""
        return f"SAY::{app[1]} ya está abierta{donde}."
    if not shutil.which("gtk-launch"):
        return "SAY::No tengo cómo abrir aplicaciones: falta gtk-launch."
    subprocess.Popen(["gtk-launch", app[0]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return f"SAY::Listo, abrí {app[1]}."


register_tool(
    "abrir_app",
    {"type": "function", "function": {
        "name": "abrir_app",
        "description": "Opens any application installed on the computer by its name (e.g. Discord, calculator).",
        "parameters": {"type": "object", "properties": {
            "app": {"type": "string", "description": "Name of the application to open."}},
            "required": ["app"]}}},
    handle_abrir_app,
    aliases=["open_app", "launch_app", "abrir_aplicacion", "abrir_programa", "open_application"],
    # Frase completa («abre discord», «BMO, ábreme la calculadora, por favor»), no «¿cómo abro…?».
    patterns=[r"^\W*(?:(?:oye|hey|bmo|vimo|bimo|ori[oó]n|oriel|uriel|orien|oriol)\W+)*(?:por\s+favor\s+)?(?:[aá]bre(?:me)?|abrir|ejecuta|inicia|lanza|ma)"
              # El «por favor» final va en un lookahead: si contara como texto literal, «abre youtube,
              # por favor» ganaría a la frase propia «abre youtube» por especificidad.
              r"\s+(?P<app>[^,.?!¿¡]+?)(?=(?:\W+(?:por\s+fa(?:vor)?|porfa|bmo|ori[oó]n|oriel|uriel|orien|oriol))*\W*$)"],
)
