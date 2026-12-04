"""Control de la TV Samsung UN60AU8000KXZL (Tizen 2021) por la red local.

Cómo habla BMO con la TV (probado en ESTA TV):
  - Apagar y volumen: teclas del control remoto por WebSocket seguro (puerto
    8002, librería samsungtvws). Funciona. La primera vez la TV pide permiso
    en pantalla; el token queda en tv_token.txt (ignorado por git).
  - Prender: Wake-on-LAN. Con la TV apagada no hay WebSocket al que hablarle.
  - Abrir apps: el comando WebSocket `ed.apps.launch` NO hace nada en este
    modelo/firmware (se probó con 3 IDs distintos de Netflix/YouTube y ambos
    modos), así que se usa DIAL (HTTP, puerto 8080), que además deja LEER si
    la app quedó corriendo. Netflix y YouTube funcionan. Jellyfin es una app
    instalada a mano (sideload): la TV la conoce por DIAL pero NO deja
    lanzarla desde red; se intenta igual y BMO avisa si no abrió.
  - Volumen: la API local solo manda "subir un paso"/"bajar un paso" y no
    dice el volumen actual. "Poner el volumen en X" se simula: bajar a 0 y
    subir X pasos (tarda unos 10-15 s y puede quedar +-1-2 pasos).

Configuración, en config.local.json (no se versiona):
    {"tv_ip": "192.168.1.50", "tv_mac": "aa:bb:cc:dd:ee:ff"}
La IP y la MAC están en el menú de red de la TV. Conviene fijarle la IP en el router.
"""
import difflib
import os
import re
import socket
import time
import unicodedata

import requests

from core.config import load_config
from tools import tool

RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TOKEN_FILE = os.path.join(RAIZ, "tv_token.txt")
PASOS_POR_DEFECTO = 5
SIN_CONFIGURAR = ("No sé dónde está la tele: pon su IP y su MAC (tv_ip y tv_mac) en config.local.json "
                  "y reiníciame.")


def _red():
    """(ip, mac, broadcast) de la TV desde la configuración; ip vacía si no está configurada."""
    c = load_config(os.path.join(RAIZ, "config.json"))
    ip = (c.get("tv_ip") or "").strip()
    broadcast = (c.get("tv_broadcast") or "").strip() or (ip.rsplit(".", 1)[0] + ".255" if ip else "")
    return ip, (c.get("tv_mac") or "").strip(), broadcast


def _ip():
    return _red()[0]


def _dial_url():
    return f"http://{_ip()}:8080/ws/apps"

# dial: nombre en DIAL | origin: cabecera que exige la app | ws_id: ID de app
# Tizen (solo respaldo) | espera: segundos que BMO espera a que arranque.
APPS = {
    "netflix": {"dial": "Netflix", "espera": 8},
    "youtube": {"dial": "YouTube", "origin": "package:com.google.android.youtube", "espera": 10},
    "jellyfin": {"dial": "Jellyfin", "ws_id": "AprZAARz4r.Jellyfin", "espera": 8},
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


_UNIDADES = {
    "cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12,
    "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiun": 21, "veintiuno": 21,
    "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25,
    "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
}
_DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
            "setenta": 70, "ochenta": 80, "noventa": 90}


def _num(valor):
    """'20', 'veinte', 'treinta y cinco por favor' -> int entre 0 y 100 (o None)."""
    texto = _sin_tildes(str(valor)).lower()
    m = re.search(r"\d+", texto)
    if m:
        return max(0, min(100, int(m.group())))
    total, visto = 0, False
    for palabra in re.findall(r"[a-z]+", texto):
        if palabra in ("cien", "ciento"):
            total, visto = 100, True
        elif palabra in _DECENAS:
            total, visto = total + _DECENAS[palabra], True
        elif palabra in _UNIDADES:
            total, visto = total + _UNIDADES[palabra], True
    return max(0, min(100, total)) if visto else None


def _clave_app(nombre):
    """'You Tube', 'la netflix', 'jelly fin' -> 'youtube' / 'netflix' / 'jellyfin' (o None)."""
    limpio = re.sub(r"\b(el|la|los|las|app|aplicacion)\b", " ", _sin_tildes(str(nombre)).lower())
    limpio = re.sub(r"[^a-z0-9]", "", limpio)
    if limpio in APPS:
        return limpio
    cerca = difflib.get_close_matches(limpio, list(APPS), n=1, cutoff=0.6)
    return cerca[0] if cerca else None


def _tv():
    from samsungtvws import SamsungTVWS
    return SamsungTVWS(host=_ip(), port=8002, token_file=TOKEN_FILE, name="BMO",
                       timeout=5, key_press_delay=0.1)


def _encendida():
    try:
        r = requests.get(f"http://{_ip()}:8001/api/v2/", timeout=2)
        return r.json()["device"].get("PowerState") == "on"
    except (requests.RequestException, ValueError, KeyError):
        return False


def _estado_dial(nombre):
    try:
        r = requests.get(f"{_dial_url()}/{nombre}", timeout=3)
        m = re.search(r"<state>(.*?)</state>", r.text)
        return m.group(1) if m else None
    except requests.RequestException:
        return None


def _esperar_corriendo(nombre, segundos):
    """True si la app queda 'running' en 2 lecturas seguidas.

    Al arrancar, DIAL parpadea (running/stopped/running), por eso no basta
    una sola lectura.
    """
    limite = time.time() + segundos
    seguidas = 0
    while time.time() < limite:
        seguidas = seguidas + 1 if _estado_dial(nombre) == "running" else 0
        if seguidas >= 2:
            return True
        time.sleep(1)
    return False


def _abrir_app(clave):
    app = APPS[clave]
    cabeceras = {"Content-Type": "text/plain; charset=utf-8"}
    if app.get("origin"):
        cabeceras["Origin"] = app["origin"]
    try:
        requests.post(f"{_dial_url()}/{app['dial']}", data="", headers=cabeceras, timeout=6)
    except requests.RequestException:
        pass
    if _esperar_corriendo(app["dial"], app["espera"]):
        return True
    if app.get("ws_id"):  # respaldo: en esta TV no suele funcionar, pero no cuesta nada
        try:
            _tv().run_app(app["ws_id"], app_type="NATIVE_LAUNCH")
        except Exception:
            return False
        return _esperar_corriendo(app["dial"], app["espera"])
    return False


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@tool(
    descripcion="Turns ON the Samsung TV (televisor)",
    frases=["prende la tele", "enciende la tele", "prende el televisor", "enciende el televisor",
            "prende la tv", "enciende la tv", "prende la television", "enciende la television"],
)
def tv_encender():
    ip, tv_mac, broadcast = _red()
    if not ip or not tv_mac:
        return SIN_CONFIGURAR
    if _encendida():
        return "La tele ya está prendida."
    mac = bytes.fromhex(tv_mac.replace(":", "").replace("-", ""))
    paquete = b"\xff" * 6 + mac * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(3):
            s.sendto(paquete, (broadcast, 9))
            time.sleep(0.2)
    for _ in range(10):
        time.sleep(1)
        if _encendida():
            return "Listo, la tele está prendida."
    return "Mandé la señal de encendido, pero la tele todavía no responde. Puede tardar un poco."


@tool(
    descripcion="Turns OFF the Samsung TV (televisor)",
    frases=["apaga la tele", "apaga el televisor", "apaga la tv", "apaga la television"],
)
def tv_apagar():
    if not _ip():
        return SIN_CONFIGURAR
    if not _encendida():
        return "La tele ya está apagada."
    _tv().send_key("KEY_POWER")
    return "Listo, apagué la tele."


@tool(
    descripcion="Opens an app on the Samsung TV: netflix, youtube or jellyfin",
    frases=["abre {app} en la tele", "abre {app} en el televisor", "abre {app} en la tv",
            "pon {app} en la tele", "pon {app} en el televisor", "pon {app} en la tv"],
    parametros={"app": "App to open on the TV: netflix, youtube or jellyfin"},
)
def tv_abrir_app(app):
    if not _ip():
        return SIN_CONFIGURAR
    clave = _clave_app(app)
    if not clave:
        return "No conozco esa app en la tele. Sé abrir Netflix, YouTube y Jellyfin."
    if not _encendida():
        return "La tele está apagada. Pídeme que la prenda primero."
    nombre = APPS[clave]["dial"]
    if _abrir_app(clave):
        return f"Listo, abrí {nombre} en la tele."
    return f"No logré abrir {nombre} en la tele."


@tool(
    descripcion="Raises the TV volume by N steps (relative, not an absolute level)",
    frases=["sube el volumen de la tele {cantidad}", "sube {cantidad} el volumen de la tele",
            "sube el volumen de la tv {cantidad}", "sube el volumen de la tele",
            "sube el volumen de la tv"],
    parametros={"cantidad": "Number of volume steps to raise"},
)
def tv_subir_volumen(cantidad: int = PASOS_POR_DEFECTO):
    if not _ip():
        return SIN_CONFIGURAR
    n = _num(cantidad)
    if n is None:
        return "No entendí cuánto subir el volumen."
    _tv().send_key("KEY_VOLUP", times=n)
    return f"Subí el volumen de la tele {n}."


@tool(
    descripcion="Lowers the TV volume by N steps (relative, not an absolute level)",
    frases=["baja el volumen de la tele {cantidad}", "baja {cantidad} el volumen de la tele",
            "baja el volumen de la tv {cantidad}", "baja el volumen de la tele",
            "baja el volumen de la tv"],
    parametros={"cantidad": "Number of volume steps to lower"},
)
def tv_bajar_volumen(cantidad: int = PASOS_POR_DEFECTO):
    if not _ip():
        return SIN_CONFIGURAR
    n = _num(cantidad)
    if n is None:
        return "No entendí cuánto bajar el volumen."
    _tv().send_key("KEY_VOLDOWN", times=n)
    return f"Bajé el volumen de la tele {n}."


@tool(
    descripcion="Sets the TV volume to an absolute level from 0 to 100",
    frases=["pon el volumen de la tele en {nivel}", "pon el volumen de la tele a {nivel}",
            "sube el volumen de la tele a {nivel}", "baja el volumen de la tele a {nivel}",
            "pon el volumen de la tv en {nivel}", "pon el volumen de la tv a {nivel}",
            "volumen de la tele en {nivel}"],
    parametros={"nivel": "Target volume level from 0 to 100"},
)
def tv_fijar_volumen(nivel: int):
    if not _ip():
        return SIN_CONFIGURAR
    n = _num(nivel)
    if n is None:
        return "No entendí a qué nivel poner el volumen."
    tv = _tv()
    tv.send_key("KEY_VOLDOWN", times=100)  # llevar a 0 (la TV no informa el volumen actual)
    tv.send_key("KEY_VOLUP", times=n)
    return f"Listo, volumen de la tele en {n}."
