"""«Cierra Spotify», «cierra WhatsApp y Discord»: cierra ventanas abiertas (Hyprland, `hyprctl`).

Busca la ventana por clase o título (`hyprctl clients -j`) y la cierra con `closewindow` (como el botón
de cerrar: la app puede guardar o preguntar). Lo que abre `abrir_whatsapp` o «abre Google» es una
pestaña del navegador: si esa pestaña es la que se ve (el título de la ventana la nombra) se cierra
solo la pestaña (Ctrl+W en esa ventana); si no, se avisa, porque cerrar la ventana cerraría las demás.

2026-12-12: «Sierra WhatsApp y Spotify» volvía a ABRIR WhatsApp (no había cómo cerrar nada).
"""
import json
import re
import shutil
import subprocess
import unicodedata

from tools.registry import register_tool

NAVEGADORES = ("google-chrome", "chromium", "firefox", "brave", "vivaldi", "opera", "zen", "librewolf",
               "microsoft-edge")
# Nombres dichos → cómo se llaman sus ventanas.
ALIAS = {"chrome": "google-chrome", "google chrome": "google-chrome", "navegador": "google-chrome",
         "terminal": "alacritty", "la terminal": "alacritty", "claude": "com.anthropic.claude",
         "cloud": "com.anthropic.claude", "cloud code": "com.anthropic.claude", "codigo": "code"}
_PARTIR = re.compile(r"\s*(?:,|\by\b|\btambi[eé]n\b|\badem[aá]s\b)\s*")
_RELLENO = re.compile(r"\b(?:por\s+fa(?:vor)?|porfa|porfis|ya|ahora|todo|toda|todos|tambi[eé]n|la\s+ventana\s+de"
                      r"|la\s+app\s+de|la\s+aplicaci[oó]n\s+de|el\s+programa\s+de|la\s+pesta[nñ]a\s+de)\b", re.I)


def _plegar(texto):
    sin = "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9.\- ]", " ", sin).split())


def nombres_pedidos(texto):
    """«WhatsApp y Spotify también, por favor» → ["whatsapp", "spotify"]."""
    limpio = _RELLENO.sub(" ", texto or "")
    nombres = []
    for pedazo in _PARTIR.split(limpio):
        p = re.sub(r"^(?:el|la|los|las|mi|mis)\s+", "", _plegar(pedazo)).strip(" .-")
        if p and p not in nombres:
            nombres.append(p)
    return nombres


def ventanas():
    """[{address, class, title}] de `hyprctl clients -j` ([] si no hay Hyprland)."""
    if not shutil.which("hyprctl"):
        return []
    try:
        r = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True, timeout=3)
        return [c for c in json.loads(r.stdout or "[]") if c.get("mapped", True)]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def elegir(nombre, lista):
    """(ventanas nativas a cerrar, ventanas de navegador cuya pestaña visible es esa)."""
    q = ALIAS.get(nombre, nombre)
    nativas, pestanas, por_titulo = [], [], []
    for v in lista:
        clase = _plegar(v.get("class") or v.get("initialClass"))
        titulo = _plegar(v.get("title"))
        es_nav = any(n in clase for n in NAVEGADORES)
        por_clase = q == clase or (len(q) >= 4 and (q in clase or clase.split(".")[-1] == q))
        if por_clase:
            nativas.append(v)
        elif es_nav and re.search(rf"\b{re.escape(q)}\b", titulo):
            pestanas.append(v)
        elif not es_nav and len(q) >= 4 and re.search(rf"\b{re.escape(q)}\b", titulo):
            por_titulo.append(v)
    # El título solo cuenta si ninguna ventana es de esa app: «cierra spotify» no debe cerrar la terminal
    # que tiene abierto «nvim spotify.py».
    return (nativas or ([] if pestanas else por_titulo)), pestanas


def _hyprctl(*args):
    subprocess.run(["hyprctl", "dispatch", *args], capture_output=True, timeout=3)


def handle_cerrar_app(args=None, context=None):
    nombres = nombres_pedidos((args or {}).get("app") or "")
    if not nombres:
        return "SAY::¿Qué cierro?"
    if not shutil.which("hyprctl"):
        return "SAY::No tengo cómo cerrar ventanas aquí: falta hyprctl."
    lista = ventanas()
    cerradas, en_pestana, no_estan = [], [], []
    for nombre in nombres:
        nativas, pestanas = elegir(nombre, lista)
        for v in nativas:
            _hyprctl("closewindow", f"address:{v['address']}")
        for v in pestanas:
            _hyprctl("sendshortcut", "CTRL, W", f"address:{v['address']}")
        if nativas or pestanas:
            cerradas.append(nombre)
        elif nombre in ("whatsapp", "youtube", "google", "gmail", "univalle"):
            en_pestana.append(nombre)
        else:
            no_estan.append(nombre)
    partes = []
    if cerradas:
        partes.append("Listo, cerré " + _lista(cerradas) + ".")
    if en_pestana:
        partes.append(f"{_lista(en_pestana).capitalize()} está en una pestaña del navegador que no está a la "
                      "vista; ciérrala tú para no cerrar las demás.")
    if no_estan:
        partes.append(f"No veo abierto {_lista(no_estan)}.")
    return "SAY::" + " ".join(partes)


def _lista(nombres):
    bonitos = [n.capitalize() if n.islower() else n for n in nombres]
    return bonitos[0] if len(bonitos) == 1 else ", ".join(bonitos[:-1]) + " y " + bonitos[-1]


register_tool(
    "cerrar_app",
    {"type": "function", "function": {
        "name": "cerrar_app",
        "description": "Closes open applications or windows on the computer by name (e.g. Spotify, Discord).",
        "parameters": {"type": "object", "properties": {
            "app": {"type": "string", "description": "Name(s) of the application(s) to close."}},
            "required": ["app"]}}},
    handle_cerrar_app,
    aliases=["close_app", "cerrar_aplicacion", "cerrar_programa", "close_application", "cerrar_ventana"],
    # «Sierra»: así oye Nemotron «cierra» (log del 12-dic). Frase completa: «cierra la puerta…» no cuenta
    # porque no hay ventana que se llame así (y responde «No veo abierto…»).
    patterns=[r"^\W*(?:(?:oye|hey|bmo|vimo|bimo|pimo|ori[oó]n|oriel|uriel|orien|oriol)\W+)*"
              r"(?:(?:por\s+favor|podr[ií]as|puedes|me\s+haces\s+el\s+favor\s+y)\s+)?"
              r"(?:ci[eé]rra(?:me|s)?|sierra|cerrar(?:me)?|close)\s+(?P<app>[^?¿!¡]+?)\W*$"],
)
