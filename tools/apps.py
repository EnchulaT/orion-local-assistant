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


def handle_abrir_app(args=None, context=None):
    pedido = ((args or {}).get("app") or "").strip()
    pedido = re.sub(r"^(?:el|la|los|las|mi)\s+(?:programa|aplicaci[oó]n|app)?\s*", "", pedido, flags=re.I).strip()
    app = buscar(pedido, _apps())
    if app is None:
        _cache["apps"] = None                     # quizá la instalaste hace poco: se relee la próxima vez
        return f"SAY::No encontré ninguna aplicación que se llame {pedido}."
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
    patterns=[r"^\W*(?:(?:oye|hey|bmo|vimo|bimo)\W+)*(?:por\s+favor\s+)?(?:[aá]bre(?:me)?|abrir|ejecuta|inicia|lanza)"
              # El «por favor» final va en un lookahead: si contara como texto literal, «abre youtube,
              # por favor» ganaría a la frase propia «abre youtube» por especificidad.
              r"\s+(?P<app>[^,.?!¿¡]+?)(?=(?:\W+(?:por\s+fa(?:vor)?|porfa|bmo))*\W*$)"],
)
