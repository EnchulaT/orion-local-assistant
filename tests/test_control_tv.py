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
    monkeypatch.setattr(tv, "_encendida", lambda: True)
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


def test_visible_por_rest_cuenta_aunque_dial_diga_stopped(monkeypatch):
    monkeypatch.setattr(tv, "_app_visible", lambda i: True)
    monkeypatch.setattr(tv, "_estado_dial", lambda n: "stopped")
    monkeypatch.setattr(tv.time, "sleep", lambda s: None)
    assert tv._esperar_corriendo("YouTube", 5, tizen_id="111299001912") is True


def test_en_segundo_plano_no_cuenta(monkeypatch):
    monkeypatch.setattr(tv, "_app_visible", lambda i: False)
    monkeypatch.setattr(tv, "_estado_dial", lambda n: "running")
    monkeypatch.setattr(tv.time, "sleep", lambda s: None)
    assert tv._esperar_corriendo("YouTube", 0.05, tizen_id="111299001912") is False


def test_sin_rest_usa_dial(monkeypatch):
    monkeypatch.setattr(tv, "_app_visible", lambda i: None)
    monkeypatch.setattr(tv, "_estado_dial", lambda n: "running")
    monkeypatch.setattr(tv.time, "sleep", lambda s: None)
    assert tv._esperar_corriendo("Netflix", 5, tizen_id="3201907018807") is True


def test_app_visible_sin_red_da_none(monkeypatch):
    import requests

    def falla(*a, **k):
        raise requests.ConnectionError()
    monkeypatch.setattr(tv, "_ip", lambda: "10.0.0.2")
    monkeypatch.setattr(tv.requests, "get", falla)
    assert tv._app_visible("111299001912") is None


@pytest.mark.parametrize("inicial, final, envios, respuesta", [
    (True, True, 0, "ya está prendida"),
    (False, True, 3, "Listo"),
    (False, False, 3, "todavía no responde"),
])
def test_encendido_solo_confirma_si_responde(monkeypatch, inicial, final, envios, respuesta):
    from unittest.mock import MagicMock

    red = ("192.168.0.40", "aa:bb:cc:dd:ee:ff", "192.168.0.255")
    monkeypatch.setattr(tv, "_red", lambda: red)
    estados = iter([inicial])
    monkeypatch.setattr(tv, "_encendida", lambda: next(estados, final))
    monkeypatch.setattr(tv.time, "sleep", lambda _: None)
    socket = MagicMock()
    monkeypatch.setattr(tv.socket, "socket", socket)
    assert respuesta in tv.tv_encender()
    if inicial:
        socket.assert_not_called()
    llamadas = socket.return_value.__enter__.return_value.sendto.call_args_list
    assert len(llamadas) == envios
    for llamada in llamadas:
        assert llamada.args == (b"\xff" * 6 + bytes.fromhex("aabbccddeeff") * 16, (red[2], 9))


# --- H09: estado antes de continuar, con tiempos acotados -------------------------------------
class _Resp:
    def __init__(self, power):
        self.power = power

    def json(self):
        return {"device": {"PowerState": self.power}}


def _estado(monkeypatch, leer, vecino=lambda ip: False):
    monkeypatch.setattr(tv, "_red", lambda: ("10.0.0.2", "aa:bb:cc:dd:ee:ff", "10.0.0.255"))
    return tv.estado_tv(timeout=0.5, leer=leer, vecino=vecino)


def test_h09_encendida(monkeypatch):
    assert _estado(monkeypatch, lambda u, t: _Resp("on")) == "encendida"


def test_h09_en_espera_responde_pero_no_esta_encendida(monkeypatch):
    assert _estado(monkeypatch, lambda u, t: _Resp("standby")) == "apagada"


def _falla(exc):
    def leer(u, t):
        raise exc
    return leer


def test_h09_apagada_si_la_red_la_ve_pero_no_atiende(monkeypatch):
    import requests
    assert _estado(monkeypatch, _falla(requests.Timeout()), vecino=lambda ip: True) == "apagada"
    assert _estado(monkeypatch, _falla(requests.ConnectionError()), vecino=lambda ip: True) == "apagada"


def test_h09_sin_respuesta_si_nadie_contesta_en_esa_ip(monkeypatch):
    import requests
    assert _estado(monkeypatch, _falla(requests.Timeout())) == "sin_respuesta"
    assert _estado(monkeypatch, _falla(requests.ConnectionError())) == "sin_respuesta"


def test_h09_respuesta_rara_nunca_lanza(monkeypatch):
    class Mala:
        def json(self):
            raise ValueError("no es json")
    assert _estado(monkeypatch, lambda u, t: Mala()) == "sin_respuesta"


def test_h09_pasa_el_tiempo_limite_a_la_consulta(monkeypatch):
    vistos = []
    monkeypatch.setattr(tv, "_red", lambda: ("10.0.0.2", "", ""))
    tv.estado_tv(timeout=1.5, leer=lambda u, t: vistos.append(t) or _Resp("on"))
    assert vistos == [1.5]


def test_h09_las_tools_distinguen_apagada_de_sin_respuesta(monkeypatch):
    monkeypatch.setattr(tv, "_red", lambda: ("10.0.0.2", "aa:bb:cc:dd:ee:ff", "10.0.0.255"))
    import requests
    monkeypatch.setattr(tv.requests, "get", lambda *a, **k: (_ for _ in ()).throw(requests.Timeout()))
    monkeypatch.setattr(tv, "_vecino_alcanzable", lambda ip: True)
    assert "apagada" in tv.tv_abrir_app(app="netflix")
    assert tv.tv_apagar() == "La tele ya está apagada."
    assert "apagada" in tv.tv_subir_volumen(cantidad="3")
    monkeypatch.setattr(tv, "_vecino_alcanzable", lambda ip: False)
    assert "no responde en la red" in tv.tv_abrir_app(app="netflix")
    assert "no responde en la red" in tv.tv_apagar()
    assert "no responde en la red" in tv.tv_fijar_volumen(nivel="10")
