"""cerrar_app (tools/cerrar.py) y estado_pc (tools/estado_pc.py), sin Hyprland ni procesos reales."""
import collections

import pytest

import tools
from tools import cerrar, estado_pc

VENTANAS = [
    {"address": "0x1", "class": "Spotify", "title": "Spotify Premium"},
    {"address": "0x2", "class": "discord", "title": "Discord | #general"},
    {"address": "0x3", "class": "google-chrome", "title": "WhatsApp - Google Chrome"},
    {"address": "0x4", "class": "com.anthropic.claude", "title": "Claude"},
    {"address": "0x5", "class": "Alacritty", "title": "nvim spotify.py"},
]


@pytest.fixture
def hypr(monkeypatch):
    """Finge hyprctl: ventanas fijas y guarda los dispatch en una lista."""
    llamadas = []
    monkeypatch.setattr(cerrar.shutil, "which", lambda _: "/usr/bin/hyprctl")
    monkeypatch.setattr(cerrar, "ventanas", lambda: VENTANAS)
    monkeypatch.setattr(cerrar, "_hyprctl", lambda *a: llamadas.append(a))
    return llamadas


# --- atajos ---

@pytest.mark.parametrize("frase, app", [
    ("cierra spotify", "spotify"),
    ("Sierra WhatsApp y Spotify", "WhatsApp y Spotify"),
    ("BMO, por favor cierra discord", "discord"),
    ("ciérrame el navegador", "el navegador"),
])
def test_atajo_cerrar(frase, app):
    hit = tools.match_shortcut(frase, {})
    assert hit and hit[0] == "cerrar_app" and hit[1]["app"] == app


@pytest.mark.parametrize("frase", [
    "qué está ocupando mi ramo",
    "qué está gastando la cpu",
    "cuánto disco me queda",
    "Podría revisar el espacio en disco, por favor",
    "¿Puedes consultar el espacio libre del disco?",
    "cuánta memoria tengo",
    "qué procesos están abiertos",
])
def test_atajo_estado_pc(frase):
    hit = tools.match_shortcut(frase, {})
    assert hit and hit[0] == "estado_pc"


# --- cerrar_app ---

def test_nombres_pedidos():
    assert cerrar.nombres_pedidos("WhatsApp y Spotify también, por favor") == ["whatsapp", "spotify"]
    assert cerrar.nombres_pedidos("el Discord, la terminal") == ["discord", "terminal"]


def test_elegir_por_clase_y_pestana():
    nativas, pestanas = cerrar.elegir("spotify", VENTANAS)
    assert [v["address"] for v in nativas] == ["0x1"]      # no la terminal con «spotify.py» en el título
    assert pestanas == []
    nativas, pestanas = cerrar.elegir("whatsapp", VENTANAS)
    assert nativas == [] and [v["address"] for v in pestanas] == ["0x3"]
    nativas, _ = cerrar.elegir("claude", VENTANAS)          # alias → com.anthropic.claude
    assert [v["address"] for v in nativas] == ["0x4"]


def test_cierra_ventana_y_pestana(hypr):
    r = cerrar.handle_cerrar_app({"app": "Spotify y WhatsApp"})
    assert ("closewindow", "address:0x1") in hypr
    assert ("sendshortcut", "CTRL, W", "address:0x3") in hypr
    assert r == "SAY::Listo, cerré Spotify y Whatsapp."


def test_no_esta_abierto(hypr):
    r = cerrar.handle_cerrar_app({"app": "la puerta"})
    assert hypr == [] and r == "SAY::No veo abierto Puerta."


def test_pestana_no_visible_avisa(hypr):
    r = cerrar.handle_cerrar_app({"app": "youtube"})
    assert hypr == [] and "pestaña del navegador" in r


def test_sin_nombre_o_sin_hyprctl(monkeypatch):
    assert cerrar.handle_cerrar_app({"app": ""}) == "SAY::¿Qué cierro?"
    monkeypatch.setattr(cerrar.shutil, "which", lambda _: None)
    assert "hyprctl" in cerrar.handle_cerrar_app({"app": "spotify"})


# --- estado_pc ---

GB = 1024 ** 3


@pytest.fixture
def sistema(monkeypatch):
    monkeypatch.setattr(estado_pc, "_ram", lambda: (16 * GB, 6 * GB))
    tablas = {"rss": [("Chrome", 3 * GB), ("el modelo de lenguaje", 2 * GB), ("Spotify", 400 * 1024 ** 2)],
              "cpu": [("Chrome", 35.0), ("Python", 12.4), ("bash", 0.2)]}
    monkeypatch.setattr(estado_pc, "procesos", lambda clave: tablas[clave])
    Uso = collections.namedtuple("Uso", "total used free")
    monkeypatch.setattr(estado_pc.shutil, "disk_usage",
                        lambda ruta: Uso(60 * GB, 57 * GB, int(2.9 * GB)) if ruta == "/" else Uso(400 * GB, 0, 43 * GB))


def test_respuesta_ram(sistema):
    r = estado_pc.respuesta("qué está ocupando mi ramo")
    assert r.startswith("Estás usando 10 gigas de RAM de 16 gigas; te quedan 6 gigas libres.")
    assert "Chrome con 3 gigas" in r and "Spotify con 400 megas" in r


def test_respuesta_cpu(sistema):
    r = estado_pc.respuesta("qué está gastando la CPU")
    assert r == "Lo que más está usando la CPU ahora: Chrome con 35 por ciento, Python con 12 por ciento."


def test_respuesta_disco(sistema):
    r = estado_pc.respuesta("cuánto disco me queda")
    assert r == ("En el disco del sistema te quedan 2,9 gigas de 60 gigas, "
                 "y en tu carpeta personal 43 gigas de 400 gigas.")


def test_cpu_tranquila(monkeypatch):
    monkeypatch.setattr(estado_pc, "procesos", lambda clave: [("bash", 0.1)])
    assert "tranquila" in estado_pc.respuesta("cpu")


def test_handler_dice_tal_cual(sistema):
    assert estado_pc.handle_estado_pc({"texto": "cpu"}).startswith("SAY::Lo que más")


@pytest.mark.parametrize("frase", ["¿Cuántas RAM estás usando tú de mi computadora?",
                                   "cuánta memoria consumes", "cuánta RAM usa Orión"])
def test_ram_del_asistente(frase, monkeypatch):
    import tools
    monkeypatch.setattr(estado_pc.recursos, "procesos", lambda: [{"rss_mib": 1536}, {"rss_mib": 2048}])
    nombre, args = tools.match_shortcut(frase)
    assert nombre == "estado_pc"
    assert "3,5 gigas" in estado_pc.handle_estado_pc(args)


def test_ram_de_una_app(sistema):
    assert estado_pc.respuesta("¿Cuánta RAM está usando Google?") == "Chrome está usando aproximadamente 3 gigas de RAM."
    assert "400 megas" in estado_pc.respuesta("cuánta RAM usa Spotify")
    assert "No encuentro Firefox" in estado_pc.respuesta("cuánta RAM usa Firefox")
