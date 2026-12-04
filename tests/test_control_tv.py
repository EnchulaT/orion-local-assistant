"""La TV se configura en config.local.json; sin configurar, sus tools lo dicen en vez de fallar."""
import pytest

import tools.mis_tools.control_tv as tv


def test_sin_configurar_avisa(monkeypatch):
    monkeypatch.setattr(tv, "_red", lambda: ("", "", ""))
    for herramienta in (tv.tv_encender, tv.tv_apagar, tv.tv_subir_volumen, tv.tv_bajar_volumen):
        assert "config.local.json" in herramienta()
    assert "config.local.json" in tv.tv_abrir_app(app="netflix")
    assert "config.local.json" in tv.tv_fijar_volumen(nivel=10)


def test_broadcast_por_defecto(monkeypatch):
    monkeypatch.setattr(tv, "load_config", lambda ruta: {"tv_ip": "192.168.0.40", "tv_mac": "aa:bb:cc:dd:ee:ff"})
    assert tv._red() == ("192.168.0.40", "aa:bb:cc:dd:ee:ff", "192.168.0.255")


class _TVFalsa:
    """Volumen por UPnP (o caído, con upnp=False) y teclas de respaldo."""
    def __init__(self, volumen=5, upnp=True):
        self.volumen, self.upnp, self.teclas = volumen, upnp, []

    def upnp_(self, accion, extra=""):
        import re
        import requests
        if not self.upnp:
            raise requests.ConnectionError("sin UPnP")
        if accion == "SetVolume":
            self.volumen = int(re.search(r"\d+", extra).group())
            return ""
        return f"<CurrentVolume>{self.volumen}</CurrentVolume>"

    def send_key(self, tecla):
        self.teclas.append(tecla)


@pytest.fixture
def tele(monkeypatch):
    t = _TVFalsa()
    monkeypatch.setattr(tv, "_red", lambda: ("10.0.0.2", "aa:bb:cc:dd:ee:ff", "10.0.0.255"))
    monkeypatch.setattr(tv, "_upnp", t.upnp_)
    monkeypatch.setattr(tv, "_tv", lambda: t)
    monkeypatch.setattr(tv, "RESPALDO_PAUSA_S", 0)
    return t


def test_subir_veinte_sube_veinte(tele):
    assert tv.tv_subir_volumen(cantidad="veinte niveles") == "Listo, la tele quedó en 25."
    assert tele.volumen == 25 and tele.teclas == []


def test_fijar_y_bajar_son_exactos(tele):
    tv.tv_fijar_volumen(nivel="13")
    assert tele.volumen == 13
    tv.tv_bajar_volumen(cantidad="20")
    assert tele.volumen == 0
    assert tv.tv_volumen_actual() == "La tele está en 0."


def test_sin_upnp_usa_teclas(tele):
    tele.upnp = False
    tv.tv_subir_volumen(cantidad="3")
    assert tele.teclas == ["KEY_VOLUP"] * 3
    tele.teclas.clear()
    tv.tv_fijar_volumen(nivel="2")
    assert tele.teclas == ["KEY_VOLDOWN"] * 100 + ["KEY_VOLUP"] * 2
