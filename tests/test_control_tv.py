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


# --- H13: controles locales y app activa -------------------------------------------------------
@pytest.fixture
def mando(monkeypatch):
    t = _TVFalsa()
    monkeypatch.setattr(tv, "_red", lambda: ("10.0.0.2", "aa:bb:cc:dd:ee:ff", "10.0.0.255"))
    monkeypatch.setattr(tv, "_tv", lambda: t)
    monkeypatch.setattr(tv, "_encendida", lambda: True)
    monkeypatch.setattr(tv, "ESPERA_NAVEGACION_S", 0)
    return t


def _apps(monkeypatch, *secuencia):
    """Cada llamada a app_activa() consume un elemento: clave de app visible, None (ninguna) o «?» (sin respuesta)."""
    it, actual = iter(secuencia), {}
    original = getattr(tv.app_activa, "__wrapped__", tv.app_activa)

    def visible(tizen_id):
        if actual["v"] == "?":
            return None
        return actual["v"] == next(k for k, a in tv.APPS.items() if a["tizen_id"] == tizen_id)

    def app_activa():
        actual["v"] = next(it)
        return original()
    monkeypatch.setattr(tv, "_app_visible", visible)
    app_activa.__wrapped__ = original
    monkeypatch.setattr(tv, "app_activa", app_activa)


def test_h13_atajos_de_voz():
    from tools.registry import match_shortcut
    for frase, accion in (("pausa el video en la tele", "pausa"), ("reanuda la tele", "reanuda"),
                          ("adelanta en el televisor", "adelanta"), ("ve al inicio de la tele", "inicio"),
                          ("atrás en la tv", "atrás")):
        m = match_shortcut(frase)
        assert m and m[0] == "tv_control" and m[1]["accion"] == accion, frase
    assert match_shortcut("pausa en spotify")[0] == "spotify_control"
    assert (match_shortcut("qué app está abierta en la tele") or ("",))[0] == "tv_app_activa"


def test_h13_pausa_manda_la_tecla_y_no_afirma_que_se_aplico(mando, monkeypatch):
    _apps(monkeypatch, "youtube")
    r = tv.tv_control(accion="pausa")
    assert mando.teclas == ["KEY_PAUSE"]
    assert "YouTube" in r and "no me dice si lo aplicó" in r


def test_h13_solo_teclas_de_reproduccion_y_navegacion(mando):
    assert "No entendí" in tv.tv_control(accion="apagar")
    assert "No entendí" in tv.tv_control(accion="KEY_POWER")
    assert mando.teclas == []


def test_h13_inicio_comprueba_que_salio_de_la_app(mando, monkeypatch):
    _apps(monkeypatch, "netflix", None)
    assert tv.tv_control(accion="inicio") == "Listo, salí de Netflix."
    assert mando.teclas == ["KEY_HOME"]


def test_h13_si_la_app_sigue_abierta_lo_dice(mando, monkeypatch):
    _apps(monkeypatch, "netflix", "netflix")
    assert "Netflix sigue abierto" in tv.tv_control(accion="inicio")


def test_h13_sin_lectura_no_afirma_exito(mando, monkeypatch):
    _apps(monkeypatch, "netflix", "?")
    r = tv.tv_control(accion="atrás")
    assert "no pude comprobar" in r and "Listo" not in r


def test_h13_desconexion_a_mitad_no_dice_listo(mando, monkeypatch):
    _apps(monkeypatch, "youtube")
    def falla(tecla):
        raise ConnectionResetError("sin tele")
    mando.send_key = falla
    r = tv.tv_control(accion="pausa")
    assert "dejó de responder" in r and "No sé si se ejecutó" in r and "Listo" not in r


def test_h13_tele_apagada_o_ausente_no_manda_nada(mando, monkeypatch):
    monkeypatch.setattr(tv, "_encendida", lambda: False)
    monkeypatch.setattr(tv, "_ULTIMO_ESTADO", "sin_respuesta")
    assert "no responde en la red" in tv.tv_control(accion="pausa")
    assert "no responde en la red" in tv.tv_app_activa()
    assert mando.teclas == []


def test_h13_app_activa(mando, monkeypatch):
    _apps(monkeypatch, "jellyfin")
    assert tv.tv_app_activa() == "Tienes Jellyfin abierto en la tele."
    _apps(monkeypatch, None)
    monkeypatch.setattr(tv, "_app_corriendo", lambda i: False)
    assert "No veo Netflix, YouTube ni Jellyfin" in tv.tv_app_activa()
    _apps(monkeypatch, "?")
    assert "no me dejó ver" in tv.tv_app_activa()


def test_h13_app_corriendo_sin_confirmar_pantalla(mando, monkeypatch):
    """YouTube en su pantalla de perfiles: la TV dice running y visible=false."""
    _apps(monkeypatch, None)
    monkeypatch.setattr(tv, "_app_corriendo", lambda i: i == tv.APPS["youtube"]["tizen_id"])
    r = tv.tv_app_activa()
    assert "YouTube está corriendo" in r and "no puedo confirmar" in r and "Tienes" not in r
    monkeypatch.setattr(tv, "_app_corriendo", lambda i: True)
    _apps(monkeypatch, None)
    assert "Netflix y YouTube y Jellyfin están corriendo" in tv.tv_app_activa()
    _apps(monkeypatch, None)
    monkeypatch.setattr(tv, "_app_corriendo", lambda i: i == tv.APPS["youtube"]["tizen_id"])
    monkeypatch.setattr(tv, "_abrir_app", lambda clave: False)
    assert "no puedo confirmar que esté en pantalla" in tv.tv_abrir_app(app="youtube")


# --- elegir el perfil de YouTube al abrirlo ------------------------------------------------------
@pytest.fixture
def perfil(monkeypatch, mando):
    esperas = []
    monkeypatch.setattr(tv, "_espera_perfil_s", lambda: 5.0)
    monkeypatch.setattr(tv.time, "sleep", lambda s: esperas.append(s))
    mando.esperas = esperas
    return mando


def test_perfil_espera_cinco_segundos_y_pulsa_enter(perfil):
    assert tv._elegir_perfil_youtube(False) is True
    assert perfil.esperas == [5.0] and perfil.teclas == ["KEY_ENTER"]


@pytest.mark.parametrize("estaba", [True, None])
def test_perfil_no_pulsa_si_ya_corria_o_no_se_sabe(perfil, estaba):
    assert tv._elegir_perfil_youtube(estaba) is False
    assert perfil.teclas == [] and perfil.esperas == []


def test_perfil_apagado_por_defecto(perfil, monkeypatch):
    monkeypatch.setattr(tv, "_espera_perfil_s", lambda: 0.0)
    assert tv._elegir_perfil_youtube(False) is False and perfil.teclas == []


def test_perfil_si_la_tele_falla_no_lanza(perfil):
    def falla(tecla):
        raise ConnectionResetError
    perfil.send_key = falla
    assert tv._elegir_perfil_youtube(False) is False


def test_perfil_solo_con_youtube_y_antes_de_confirmar(perfil, monkeypatch):
    monkeypatch.setattr(tv, "_dial_url", lambda: "http://10.0.0.2:8080/ws/apps")
    monkeypatch.setattr(tv.requests, "post", lambda *a, **k: None)
    monkeypatch.setattr(tv, "_app_corriendo", lambda i: False)
    monkeypatch.setattr(tv, "_esperar_corriendo", lambda *a: perfil.teclas.append("confirma") or True)
    tv._abrir_app("youtube")
    assert perfil.teclas == ["KEY_ENTER", "confirma"]
    perfil.teclas.clear()
    tv._abrir_app("netflix")
    assert perfil.teclas == ["confirma"]


def test_espera_de_perfil_se_lee_de_la_configuracion(monkeypatch):
    monkeypatch.setattr(tv, "load_config", lambda r: {"youtube_perfil_espera_s": 5})
    assert tv._espera_perfil_s() == 5.0
    monkeypatch.setattr(tv, "load_config", lambda r: {"youtube_perfil_espera_s": "x"})
    assert tv._espera_perfil_s() == 0.0
