import socket

import pytest

import tools
from core import local_primero as lp


@pytest.fixture
def sin_red(monkeypatch):
    """Cualquier intento de abrir una conexión de red falla y queda contado."""
    intentos = []

    def conectar(*a, **k):
        intentos.append(a)
        raise OSError("red bloqueada en la prueba")
    monkeypatch.setattr(socket.socket, "connect", conectar)
    monkeypatch.setattr(socket, "create_connection", conectar)
    monkeypatch.setattr(socket, "getaddrinfo", conectar)
    return intentos


@pytest.mark.parametrize("texto, prov", [
    ("¿Cuánta RAM me queda?", "ram"), ("cuánta memoria libre tengo", "ram"), ("¿cuánto disco me queda?", "disco"),
    ("cuánto espacio libre hay", "disco"), ("¿qué está gastando mi CPU?", "cpu"), ("¿cuánta batería me queda?", "bateria"),
    ("qué hora es", "hora"),
])
def test_f06_metricas_del_equipo_tienen_proveedor_local(texto, prov):
    assert lp.proveedor_local(texto) == prov


@pytest.mark.parametrize("texto", [
    "¿Qué es la memoria RAM?", "precio de un disco duro de 2 terabytes", "mejor procesador para juegos",
    "cómo funciona la batería de un carro", "noticias de hoy",
])
def test_f06_preguntas_del_mundo_no_son_locales(texto):
    assert lp.proveedor_local(texto) is None


@pytest.fixture
def espia_busqueda(monkeypatch):
    """Cuenta los intentos de búsqueda en internet (control positivo: una búsqueda del mundo SÍ cuenta)."""
    from tools import web_search
    llamadas = []

    def falsa(consulta, *a, **k):
        llamadas.append(consulta)
        raise OSError("sin red")
    monkeypatch.setattr(web_search, "_resultados", falsa)
    monkeypatch.setattr(web_search, "DDGS", object())
    return llamadas


def test_f06_consultas_de_ram_permanecen_locales_con_la_red_bloqueada(sin_red, espia_busqueda):
    for frase in ("¿Cuánta RAM me queda?", "¿cuánto disco me queda?", "¿qué está gastando mi CPU?", "qué hora es"):
        r = tools.match_shortcut(frase)
        assert r, frase
        out = tools.registry.execute_tool(r[0], r[1])
        assert isinstance(out, str) and out
    assert sin_red == [] and espia_busqueda == []


def test_f06_si_el_modelo_manda_la_metrica_a_la_busqueda_web_se_responde_local(sin_red, espia_busqueda):
    from tools import web_search
    for q in ("cuánta RAM libre tengo", "cuánto espacio libre me queda en el disco", "qué hora es"):
        assert web_search.handle_search_web({"query": q}).startswith("SAY::"), q
    assert sin_red == [] and espia_busqueda == []


def test_f06_control_positivo_una_busqueda_del_mundo_si_intenta_la_red(espia_busqueda):
    from tools import web_search
    out = web_search.handle_search_web({"query": "precio de un disco duro de 2 terabytes"})
    assert out == "SEARCH_ERROR" and espia_busqueda == ["precio de un disco duro de 2 terabytes"]
