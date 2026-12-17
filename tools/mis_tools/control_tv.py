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
  - Volumen: por UPnP (RenderingControl en :9197), que lee y fija el volumen
    exacto. Las teclas KEY_VOLUP/KEY_VOLDOWN quedan de respaldo: mandadas
    seguidas, la TV se traga la mayoría (20 pulsaciones subían 3).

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
_DE_LA_TELE = ("de la tele", "del televisor", "de la tv", "de la television")


def _variantes(*plantillas):
    """Cada plantilla con «{tele}» en sus cuatro formas: «sube el volumen {tele}» -> «... de la tele»,
    «... del televisor», etc."""
    return [p.replace("{tele}", t) for p in plantillas for t in _DE_LA_TELE]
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
    "netflix": {"dial": "Netflix", "tizen_id": "3201907018807", "espera": 8},
    "youtube": {"dial": "YouTube", "origin": "package:com.google.android.youtube",
                "tizen_id": "111299001912", "espera": 10},
    "jellyfin": {"dial": "Jellyfin", "ws_id": "AprZAARz4r.Jellyfin", "tizen_id": "AprZAARz4r.Jellyfin",
                 "espera": 8},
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


_UPNP_VOLUMEN = "/upnp/control/RenderingControl1"
_SOAP = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
         's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
         '<u:{accion} xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1"><InstanceID>0</InstanceID>'
         '<Channel>Master</Channel>{extra}</u:{accion}></s:Body></s:Envelope>')
RESPALDO_PAUSA_S = 0.4      # entre teclas de volumen: más rápido, la TV las pierde


def _upnp(accion, extra=""):
    r = requests.post(f"http://{_ip()}:9197{_UPNP_VOLUMEN}", data=_SOAP.format(accion=accion, extra=extra),
                      headers={"Content-Type": 'text/xml; charset="utf-8"',
                               "SOAPACTION": f'"urn:schemas-upnp-org:service:RenderingControl:1#{accion}"'},
                      timeout=3)
    r.raise_for_status()
    return r.text


def _leer_volumen():
    """Volumen actual (0-100) o None si la TV no responde por UPnP."""
    try:
        m = re.search(r"<CurrentVolume>(\d+)</CurrentVolume>", _upnp("GetVolume"))
    except requests.RequestException:
        return None
    return int(m.group(1)) if m else None


def _fijar_volumen(nivel):
    """Pone el volumen exacto. True si la TV lo aceptó por UPnP."""
    try:
        _upnp("SetVolume", f"<DesiredVolume>{max(0, min(100, nivel))}</DesiredVolume>")
        return True
    except requests.RequestException:
        return False


def _teclas(tecla, veces):
    """Respaldo sin UPnP: una tecla a la vez, con pausa."""
    tv = _tv()
    for _ in range(veces):
        tv.send_key(tecla)
        time.sleep(RESPALDO_PAUSA_S)


def _cambiar_volumen(delta):
    """Sube (delta > 0) o baja el volumen. Devuelve el nivel final si se conoce, si no None."""
    actual = _leer_volumen()
    if actual is not None and _fijar_volumen(actual + delta):
        return max(0, min(100, actual + delta))
    _teclas("KEY_VOLUP" if delta > 0 else "KEY_VOLDOWN", abs(delta))
    return None


def _tv():
    from samsungtvws import SamsungTVWS
    return SamsungTVWS(host=_ip(), port=8002, token_file=TOKEN_FILE, name="BMO",
                       timeout=5, key_press_delay=0.1)


def _vecino_alcanzable(ip):
    """True si el núcleo confirmó hace poco (ARP «REACHABLE») que alguien responde en esa IP.
    Una TV en espera no contesta ni ping ni puertos, pero su tarjeta de red sí responde ARP;
    una TV desenchufada o fuera de la red no. No genera tráfico propio: lee la tabla del sistema,
    que el intento de conexión anterior acaba de refrescar."""
    import subprocess
    try:
        salida = subprocess.run(["ip", "neigh", "show", ip], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "lladdr" in salida and "REACHABLE" in salida


def estado_tv(timeout=2.0, leer=None, vecino=None):
    """H09: «encendida», «apagada» (en espera: la red la ve pero no atiende) o «sin_respuesta»
    (no se la ve en la red). Cada consulta tarda como mucho ~`timeout` s; nunca lanza ni cuelga.
    `leer(url, timeout)` y `vecino(ip)` se inyectan para probar sin la TV."""
    global _ULTIMO_ESTADO
    leer = leer or (lambda url, t: requests.get(url, timeout=t))
    vecino = vecino or _vecino_alcanzable
    ip = _ip()
    try:
        r = leer(f"http://{ip}:8001/api/v2/", timeout)
        estado = "encendida" if r.json()["device"].get("PowerState") == "on" else "apagada"
    except requests.ConnectionError:
        # «conexión rechazada» llega rápido y prueba que el equipo está; un tiempo agotado no prueba nada
        estado = "apagada" if vecino(ip) else "sin_respuesta"
    except requests.Timeout:
        estado = "apagada" if vecino(ip) else "sin_respuesta"
    except (requests.RequestException, ValueError, KeyError, AttributeError, TypeError):
        estado = "sin_respuesta"
    _ULTIMO_ESTADO = estado
    return estado


_ULTIMO_ESTADO = "apagada"


def _encendida():
    return estado_tv() == "encendida"


def _aviso_no_encendida():
    """Qué decir cuando `_encendida()` dio False: distingue «apagada» de «no la veo en la red»."""
    if _ULTIMO_ESTADO == "sin_respuesta":
        return "No logro hablar con la tele: no responde en la red. Revisa que esté enchufada y conectada al wifi."
    return "La tele está apagada. Pídeme que la prenda primero."


def _estado_dial(nombre):
    try:
        r = requests.get(f"{_dial_url()}/{nombre}", timeout=3)
        m = re.search(r"<state>(.*?)</state>", r.text)
        return m.group(1) if m else None
    except requests.RequestException:
        return None


def _app_visible(tizen_id):
    """True/False según la API REST de Tizen; None si no responde o no sabe.

    En esta TV DIAL dice 'stopped' con YouTube abierto, así que la API REST
    es la fuente buena. 'visible' distingue app en pantalla de app en segundo plano.
    """
    try:
        r = requests.get(f"http://{_ip()}:8001/api/v2/applications/{tizen_id}", timeout=2)
        if r.status_code != 200:
            return None
        visible = r.json().get("visible")
        return visible if isinstance(visible, bool) else None
    except (requests.RequestException, ValueError, AttributeError):
        return None


def _app_corriendo(tizen_id):
    """True si la API REST dice que la app está en ejecución (en pantalla o no); None si no responde.
    «running» no distingue segundo plano de la pantalla de perfiles de YouTube: solo prueba que existe."""
    try:
        r = requests.get(f"http://{_ip()}:8001/api/v2/applications/{tizen_id}", timeout=2)
        if r.status_code != 200:
            return None
        corriendo = r.json().get("running")
        return corriendo if isinstance(corriendo, bool) else None
    except (requests.RequestException, ValueError, AttributeError):
        return None


def _esperar_corriendo(nombre, segundos, tizen_id=None):
    """True si la app queda visible en 2 lecturas seguidas.

    Cada lectura usa la API REST si puede (visible), y DIAL solo si la REST
    no responde. Al arrancar parpadea, por eso no basta una sola lectura.
    """
    limite = time.time() + segundos
    seguidas = 0
    while time.time() < limite:
        visible = _app_visible(tizen_id) if tizen_id else None
        if visible is None:
            visible = _estado_dial(nombre) == "running"
        seguidas = seguidas + 1 if visible else 0
        if seguidas >= 2:
            return True
        time.sleep(1)
    return False


def _espera_perfil_s():
    """Segundos a esperar tras lanzar YouTube antes de elegir el perfil (0 = no elegir). config.local.json."""
    try:
        return max(0.0, float(load_config(os.path.join(RAIZ, "config.json")).get("youtube_perfil_espera_s") or 0))
    except (TypeError, ValueError):
        return 0.0


def _elegir_perfil_youtube(estaba_corriendo):
    """Tras abrir YouTube desde cero aparece la pantalla «¿Quién está viendo?»: ENTER elige el perfil resaltado.
    Solo si YouTube NO estaba ya corriendo (si lo estaba, retoma lo que hacía y ENTER lo pausaría) y si
    `youtube_perfil_espera_s` > 0. True si mandó la tecla; nunca lanza."""
    espera = _espera_perfil_s()
    if not espera or estaba_corriendo is not False:        # None = no se pudo saber: mejor no pulsar
        return False
    time.sleep(espera)
    try:
        _tv().send_key("KEY_ENTER")
    except Exception:
        return False
    return True


def _abrir_app(clave):
    app = APPS[clave]
    estaba = _app_corriendo(app.get("tizen_id")) if clave == "youtube" else None
    cabeceras = {"Content-Type": "text/plain; charset=utf-8"}
    if app.get("origin"):
        cabeceras["Origin"] = app["origin"]
    try:
        requests.post(f"{_dial_url()}/{app['dial']}", data="", headers=cabeceras, timeout=6)
    except requests.RequestException:
        pass
    if clave == "youtube":
        _elegir_perfil_youtube(estaba)
    if _esperar_corriendo(app["dial"], app["espera"], app.get("tizen_id")):
        return True
    if app.get("ws_id"):  # respaldo: en esta TV no suele funcionar, pero no cuesta nada
        try:
            _tv().run_app(app["ws_id"], app_type="NATIVE_LAUNCH")
        except Exception:
            return False
        return _esperar_corriendo(app["dial"], app["espera"], app.get("tizen_id"))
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
    # «paga el televisor»: Nemotron se come la «a» de «apaga» (log del 12-dic: el router la prendió).
    frases=["apaga la tele", "apaga el televisor", "apaga la tv", "apaga la television",
            "paga la tele", "paga el televisor", "paga la tv", "paga la television"],
)
def tv_apagar():
    if not _ip():
        return SIN_CONFIGURAR
    if not _encendida():
        return ("La tele ya está apagada." if _ULTIMO_ESTADO == "apagada" else _aviso_no_encendida())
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
        return _aviso_no_encendida()
    nombre = APPS[clave]["dial"]
    if _abrir_app(clave):
        return f"Listo, abrí {nombre} en la tele."
    if _app_corriendo(APPS[clave].get("tizen_id")):
        return f"{nombre} está corriendo en la tele, pero no puedo confirmar que esté en pantalla."
    return f"Mandé a abrir {nombre}, pero la tele no me confirmó que se abrió."


@tool(
    descripcion="Raises the TV volume by N steps (relative, not an absolute level)",
    frases=_variantes("sube el volumen {tele} {cantidad}", "sube {cantidad} el volumen {tele}",
                      "sube el volumen {tele}"),
    parametros={"cantidad": "Number of volume steps to raise"},
)
def tv_subir_volumen(cantidad: int = PASOS_POR_DEFECTO):
    if not _ip():
        return SIN_CONFIGURAR
    n = _num(cantidad)
    if n is None:
        return "No entendí cuánto subir el volumen."
    if not _encendida():
        return _aviso_no_encendida()
    final = _cambiar_volumen(n)
    return f"Listo, la tele quedó en {final}." if final is not None else f"Subí el volumen de la tele {n}."


@tool(
    descripcion="Lowers the TV volume by N steps (relative, not an absolute level)",
    frases=_variantes("baja el volumen {tele} {cantidad}", "baja {cantidad} el volumen {tele}",
                      "baja el volumen {tele}"),
    parametros={"cantidad": "Number of volume steps to lower"},
)
def tv_bajar_volumen(cantidad: int = PASOS_POR_DEFECTO):
    if not _ip():
        return SIN_CONFIGURAR
    n = _num(cantidad)
    if n is None:
        return "No entendí cuánto bajar el volumen."
    if not _encendida():
        return _aviso_no_encendida()
    final = _cambiar_volumen(-n)
    return f"Listo, la tele quedó en {final}." if final is not None else f"Bajé el volumen de la tele {n}."


@tool(
    descripcion="Sets the TV volume to an absolute level from 0 to 100",
    frases=_variantes("pon el volumen {tele} en {nivel}", "pon el volumen {tele} a {nivel}",
                      "sube el volumen {tele} a {nivel}", "baja el volumen {tele} a {nivel}",
                      "fija el volumen {tele} en {nivel}", "fija el volumen {tele} a {nivel}",
                      "deja el volumen {tele} en {nivel}", "volumen {tele} en {nivel}"),
    parametros={"nivel": "Target volume level from 0 to 100"},
)
def tv_fijar_volumen(nivel: int):
    if not _ip():
        return SIN_CONFIGURAR
    n = _num(nivel)
    if n is None:
        return "No entendí a qué nivel poner el volumen."
    if not _encendida():
        return _aviso_no_encendida()
    if not _fijar_volumen(n):
        actual = _leer_volumen()
        if actual is None:          # sin UPnP ni lectura: bajar a 0 y subir n
            _teclas("KEY_VOLDOWN", 100)
            actual = 0
        _teclas("KEY_VOLUP" if n > actual else "KEY_VOLDOWN", abs(n - actual))
    return f"Listo, volumen de la tele en {n}."


@tool(
    descripcion="Tells the current TV volume level",
    frases=(_variantes("en cuanto esta el volumen {tele}", "cual es el volumen {tele}")
            + ["que volumen tiene la tele", "que volumen tiene el televisor",
               "en cuanto tiene el volumen la tele"]),
)
def tv_volumen_actual():
    if not _ip():
        return SIN_CONFIGURAR
    actual = _leer_volumen()
    return f"La tele está en {actual}." if actual is not None else "No pude leer el volumen. ¿La tele está prendida?"


# ---------------------------------------------------------------------------
# H13: controles locales y app activa, sin afirmar lo que la TV no confirma
# ---------------------------------------------------------------------------
ESPERA_NAVEGACION_S = 2.0   # lo que tarda la TV en cambiar de pantalla tras «atrás» o «inicio»
NOMBRES_APP = {"netflix": "Netflix", "youtube": "YouTube", "jellyfin": "Jellyfin"}


def app_activa():
    """(clave, comprobado): la app conocida que está en pantalla según la API REST de Tizen.
    `comprobado` es False si la TV no respondió a ninguna lectura (entonces «None» no significa «ninguna»)."""
    comprobado = False
    for clave, app in APPS.items():
        visible = _app_visible(app["tizen_id"])
        if visible is not None:
            comprobado = True
        if visible:
            return clave, True
    return None, comprobado


_TELE = r"(?:la (?:tele|tv|televisi[oó]n)|el televisor)"
# Solo teclas de reproducción y navegación: encender, apagar y volumen tienen sus propias tools.
CONTROLES = {"pausa": ("KEY_PAUSE", "pausa"), "reanuda": ("KEY_PLAY", "reanudar"),
             "continúa": ("KEY_PLAY", "reanudar"), "continua": ("KEY_PLAY", "reanudar"),
             "adelanta": ("KEY_FF", "adelantar"), "retrocede": ("KEY_REWIND", "retroceder"),
             "atrás": ("KEY_RETURN", "volver"), "atras": ("KEY_RETURN", "volver"),
             "inicio": ("KEY_HOME", "inicio")}


@tool(descripcion="Playback and navigation keys on the Samsung TV: pause, resume, fast-forward, rewind, back, home",
      patrones=[r"^\W*(?:(?:oye|ori[oó]n)\W+)*(?:ve\s+al\s+)?(?P<accion>pausa|reanuda|contin[uú]a|adelanta|retrocede|"
                r"atr[aá]s|inicio)(?:\s+(?:el\s+)?(?:v[ií]deo|la\s+reproducci[oó]n|la\s+pel[ií]cula))?"
                rf"(?:\s+(?:en|de))?\s+{_TELE}\W*$"],
      parametros={"accion": "pausa, reanuda, adelanta, retrocede, atrás or inicio"})
def tv_control(accion: str):
    if not _ip():
        return SIN_CONFIGURAR
    control = CONTROLES.get(accion.strip().lower())
    if not control:
        return "No entendí qué hacer en la tele."
    tecla, nombre = control
    if not _encendida():
        return _aviso_no_encendida()
    antes, _ = app_activa()
    donde = f" en {NOMBRES_APP[antes]}" if antes else ""
    try:
        _tv().send_key(tecla)
    except Exception:
        return f"No pude mandar «{nombre}» a la tele: dejó de responder. No sé si se ejecutó."
    if tecla in ("KEY_RETURN", "KEY_HOME"):
        time.sleep(ESPERA_NAVEGACION_S)
        despues, comprobado = app_activa()
        if not comprobado:
            return f"Mandé «{nombre}» a la tele, pero no pude comprobar qué quedó en pantalla."
        if antes and despues == antes:
            return f"Mandé «{nombre}», pero {NOMBRES_APP[antes]} sigue abierto."
        if antes and despues is None:
            return f"Listo, salí de {NOMBRES_APP[antes]}."
        return f"Mandé «{nombre}» a la tele. No puedo confirmar qué quedó en pantalla."
    return f"Mandé «{nombre}» a la tele{donde}. La tele no me dice si lo aplicó."


@tool(descripcion="Tells which app is open on the Samsung TV (Netflix, YouTube or Jellyfin)",
      frases=[f"{p} {d}" for p in ("que app esta abierta", "que hay abierto", "que app tiene abierta",
                                   "que estoy viendo") for d in ("en la tele", "en el televisor", "en la tv")])
def tv_app_activa():
    if not _ip():
        return SIN_CONFIGURAR
    if not _encendida():
        return _aviso_no_encendida()
    clave, comprobado = app_activa()
    if clave:
        return f"Tienes {NOMBRES_APP[clave]} abierto en la tele."
    if not comprobado:
        return "La tele está prendida, pero no me dejó ver qué app está abierta."
    activas = [NOMBRES_APP[k] for k, a in APPS.items() if _app_corriendo(a["tizen_id"])]
    if activas:
        return (f"{' y '.join(activas)} {'está' if len(activas) == 1 else 'están'} corriendo en la tele, pero no puedo "
                "confirmar cuál está en pantalla (puede ser un segundo plano o la pantalla de perfiles).")
    return "No veo Netflix, YouTube ni Jellyfin abiertos; puede haber otra app o la pantalla de inicio."
