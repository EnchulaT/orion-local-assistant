"""Auditoría 2: con `"internet": false` nada sale a la red pública, ni por las fuentes ni por abrir sitios.
La red doméstica (IP privada) sigue permitida."""
import socket
import pytest

from core import red


@pytest.fixture
def sin_internet(monkeypatch):
    cfg = {"internet": False}
    red.vincular(cfg)

    def prohibido(*a, **k):
        raise AssertionError("se abrió un socket con el modo sin internet")
    monkeypatch.setattr(socket.socket, "connect", prohibido)
    monkeypatch.setattr(socket, "getaddrinfo", prohibido)
    abiertos = []
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: abiertos.append(url) or True)
    yield abiertos
    red.vincular({})


def test_exigir_lanza_sin_abrir_socket(sin_internet):
    with pytest.raises(red.SinInternet):
        red.exigir()


def test_fuentes_y_paginas_no_tocan_la_red(sin_internet):
    from tools import fuentes, paginas
    with pytest.raises(OSError):
        fuentes._get("https://example.com")
    assert paginas.extraer("https://example.com") == ""


def test_google_y_deepseek_no_tocan_la_red(sin_internet):
    from core import deepseek, google_lectura
    with pytest.raises(red.SinInternet):
        google_lectura.consultar("https://x", {}, "t")
    with pytest.raises(red.SinInternet):
        deepseek.transporte_urllib("https://x", {}, b"{}", 1)


def test_abrir_sitios_se_bloquea_antes_de_abrir_el_navegador(sin_internet):
    from tools import apps, multimedia, web_search
    assert "sin internet" in apps.handle_abrir_app({"app": "github"}).lower()
    assert "sin internet" in multimedia.reproducir_youtube("gatos").lower()
    assert "sin internet" in web_search.handle_open_youtube({"query": "gatos"}).lower()
    assert sin_internet == []


def test_con_internet_vuelve_a_funcionar(monkeypatch):
    red.vincular({"internet": True})
    abiertos = []
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: abiertos.append(url) or True)
    from tools import apps
    apps.handle_abrir_app({"app": "github"})
    assert abiertos
    red.vincular({})


def test_la_red_domestica_no_depende_del_interruptor(sin_internet):
    from core import servicios_http
    assert servicios_http.es_privada("http://192.168.1.50:8096/")
