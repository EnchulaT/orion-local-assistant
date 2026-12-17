import socket
import urllib.error

import pytest

from core import servicios_http as sh


class Resp:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def abrir_que(resultado):
    llamadas = []

    def abrir(solicitud, timeout):
        llamadas.append((solicitud, timeout))
        if isinstance(resultado, BaseException):
            raise resultado
        return resultado
    abrir.llamadas = llamadas
    return abrir


def http(codigo):
    return urllib.error.HTTPError("http://192.168.1.5:8096/x", codigo, "x", {}, None)


@pytest.mark.parametrize("res, esperado", [
    (Resp(200), "disponible"),
    (http(401), "acceso_denegado"), (http(403), "acceso_denegado"),
    (http(500), "error_servicio"), (http(503), "error_servicio"),
    (http(404), "disponible"),
    (socket.timeout(), "tiempo_agotado"),
    (urllib.error.URLError(socket.timeout()), "tiempo_agotado"),
    (urllib.error.URLError(ConnectionRefusedError()), "caido"),
    (ConnectionRefusedError(), "caido"),
])
def test_g14_distingue_las_situaciones(res, esperado):
    assert sh.comprobar("http://192.168.1.5:8096/System/Info/Public", abrir=abrir_que(res)).estado == esperado


def test_g14_solo_get_credencial_en_cabecera_y_timeout():
    ab = abrir_que(Resp())
    sh.comprobar("http://192.168.1.5:8096/System/Info", token="SECRETO", timeout=2.5, abrir=ab)
    solicitud, timeout = ab.llamadas[0]
    assert solicitud.get_method() == "GET" and timeout == 2.5
    assert solicitud.get_header("X-emby-token") == "SECRETO" and "SECRETO" not in solicitud.full_url


@pytest.mark.parametrize("url", ["http://8.8.8.8/", "https://jellyfin.example.com", "ftp://192.168.1.5", "192.168.1.5"])
def test_g14_rechaza_destinos_fuera_de_la_casa_sin_abrir(url):
    ab = abrir_que(Resp())
    assert sh.comprobar(url, abrir=ab).estado == "no_permitido" and ab.llamadas == []


def test_g14_jellyfin_usa_endpoint_publico_o_autorizado_y_config_vacia():
    ab = abrir_que(Resp())
    cfg = {"jellyfin_url": "http://10.0.0.7:8096/", "jellyfin_http_timeout_s": 3}
    sh.jellyfin(cfg, abrir=ab)
    sh.jellyfin(cfg, token="t", abrir=ab)
    assert ab.llamadas[0][0].full_url.endswith("/System/Info/Public") and ab.llamadas[1][0].full_url.endswith("/System/Info")
    assert sh.jellyfin({}, abrir=ab).estado == "no_configurado"


def test_g14_frases_y_vivo():
    e = sh.comprobar("http://192.168.1.5/", abrir=abrir_que(http(403)))
    assert e.vivo and "rechazó" in sh.decir("Jellyfin", e)
    assert not sh.comprobar("http://192.168.1.5/", abrir=abrir_que(ConnectionRefusedError())).vivo


def test_g14_no_sigue_redirecciones():
    assert sh._SinRedireccion().redirect_request(None, None, 302, "x", {}, "http://8.8.8.8/") is None
    assert "restart" not in open(sh.__file__).read().lower().replace("reiniciar", "").replace("reinicia", "")


def test_g15_lista_permitida_y_rechazo_fuera_de_lista():
    cfg = {"servicios_casa": {"Pi-hole": "http://192.168.1.2/admin"}, "jellyfin_url": "http://192.168.1.5:8096"}
    ab = abrir_que(Resp())
    n, e = sh.estado_servicio("pi hole", cfg, ab)
    assert n == "Pi-hole" and e.estado == "disponible" and len(ab.llamadas) == 1
    n, e = sh.estado_servicio("Jellyfin", cfg, ab)
    assert e.estado == "disponible" and ab.llamadas[1][0].full_url.endswith("/System/Info/Public")
    n, e = sh.estado_servicio("el router del vecino", cfg, ab)
    assert e.estado == "no_permitido" and len(ab.llamadas) == 2            # no abrió nada


def test_g15_url_de_la_lista_fuera_de_la_red_tambien_se_rechaza():
    cfg = {"servicios_casa": {"Nube": "http://8.8.8.8/health"}}
    ab = abrir_que(Resp())
    assert sh.estado_servicio("nube", cfg, ab)[1].estado == "no_permitido" and ab.llamadas == []


def test_g15_tool_y_frase(monkeypatch):
    import tools
    from types import SimpleNamespace
    import tools.servicios_casa as t
    r = tools.match_shortcut("¿Está funcionando jellyfin?")
    assert r and r[0] == "estado_servicio" and r[1]["servicio"].lower() == "jellyfin"
    ctx = SimpleNamespace(config={"servicios_casa": {}})
    assert "no lo consulto" in t.handle_estado_servicio({"servicio": "Plex"}, ctx)
    monkeypatch.setattr(sh, "_abrir_real", abrir_que(ConnectionRefusedError()))
    monkeypatch.setattr(sh.estado_servicio, "__defaults__", (sh._abrir_real,))
    ctx = SimpleNamespace(config={"jellyfin_url": "http://192.168.1.5:8096"})
    assert "caído" in t.handle_estado_servicio({"servicio": "jellyfin"}, ctx)
