"""Búsqueda rápida: atajo de search_web, consulta limpia, búsqueda en paralelo y notas recortadas."""
import time

import pytest

import tools
import tools.web_search as ws

CONFIG = {"generic_tools_enabled": True, "deep_research_enabled": True, "busqueda_atajo": True}


def _tool(texto, config=CONFIG):
    m = tools.match_shortcut(texto, config)
    return m[0] if m else None


@pytest.mark.parametrize("texto", [
    "¿Quién ganó el partido de anoche?",
    "noticias de Cali",
    "busca recetas con maní",
    "Buscan Internet qué es el gabinete por la vida",
    "¿Quién es el Rubius?",
    "¿Cuándo sale la nueva temporada de Arcane?",
    "¿Cuánto está el dólar?",
    "¿Cómo quedó el Barcelona?",
])
def test_preguntas_que_buscan(texto):
    assert _tool(texto) == "search_web"


@pytest.mark.parametrize("texto", [
    "abre spotify", "¿Qué es una onomatopeya?", "¿Cómo estás?", "¿Quién eres tú?",
    "sube el volumen de la tele", "¿Qué hora es?", "¿Quién es tu creador?",
])
def test_lo_que_no_busca(texto):
    assert _tool(texto) != "search_web"


def test_los_atajos_mas_largos_siguen_ganando():
    assert _tool("busca tutoriales de maquillaje en youtube") == "open_youtube"
    assert _tool("investiga quién es el Rubius") == "deep_research"
    assert _tool("¿Podrías hacer una investigación sobre quién es el Rubius?") == "deep_research"
    assert _tool("¿qué hora es hoy?") != "search_web"


def test_el_atajo_se_apaga_con_su_clave():
    assert _tool("noticias de Cali", {**CONFIG, "busqueda_atajo": False}) != "search_web"


@pytest.mark.parametrize("texto, consulta", [
    ("¿Podrías buscar el clima en Cali hoy?", "el clima en Cali hoy"),
    ("BMO, busca información sobre los gatos, por favor", "los gatos"),
    ("Oye, ¿quién ganó el partido?", "quién ganó el partido"),
    ("noticias de Cali", "noticias de Cali"),
    ("busca", "busca"),
    ("Busca que es un agujero negro en Internet", "que es un agujero negro"),
    ("Buscan Internet qué es el gabinete por la vida", "qué es el gabinete por la vida"),
])
def test_limpiar_consulta(texto, consulta):
    assert ws.limpiar_consulta(texto) == consulta


def test_recortar_nota_se_queda_con_lo_pertinente():
    cuerpo = ("El clima de hoy es variable. " * 3 + "En Cali habrá lluvia por la tarde con 24 grados. "
              + "Otra frase de relleno sin nada que ver. " * 5)
    nota = ws.recortar_nota(cuerpo, "clima en Cali")
    assert "Cali habrá lluvia" in nota and len(nota) <= 250
    assert ws.recortar_nota("corto", "x") == "corto"


class _DDGSFalso:
    esperas = {"news": 0.0, "text": 0.0}
    respuestas = {"news": [], "text": []}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _resp(self, tipo):
        time.sleep(self.esperas[tipo])
        return list(self.respuestas[tipo])

    def news(self, q, region=None, max_results=4):
        return self._resp("news")

    def text(self, q, region=None, max_results=4):
        return self._resp("text")


@pytest.fixture
def ddgs(monkeypatch):
    monkeypatch.setattr(ws, "DDGS", _DDGSFalso)
    monkeypatch.setattr(ws.fuentes, "noticias", lambda *a, **k: [])
    monkeypatch.setattr(ws.fuentes, "wikipedia", lambda *a, **k: None)
    _DDGSFalso.esperas = {"news": 0.0, "text": 0.0}
    _DDGSFalso.respuestas = {"news": [], "text": []}
    return _DDGSFalso


def test_noticias_y_texto_van_en_paralelo(ddgs):
    ddgs.esperas = {"news": 0.5, "text": 0.5}
    ddgs.respuestas = {"news": [{"title": "N", "body": "noticia"}], "text": [{"title": "T", "body": "texto"}]}
    t = time.time()
    salida = ws.handle_search_web({"query": "noticias de hoy"})
    assert time.time() - t < 0.9 and "noticia" in salida


def test_si_noticias_viene_vacio_usa_texto(ddgs):
    ddgs.respuestas = {"news": [], "text": [{"title": "T", "body": "texto"}]}
    assert "texto" in ws.handle_search_web({"query": "noticias de hoy"})


def test_tiempo_maximo(ddgs):
    class Ctx:
        config = {"search_timeout_s": 0.2}
    ddgs.esperas = {"news": 0.0, "text": 2.0}
    t = time.time()
    assert ws.handle_search_web({"query": "gatos"}, Ctx()) == "SEARCH_EMPTY"
    assert time.time() - t < 1.0


@pytest.mark.parametrize("texto", ["¿Cómo está el clima hoy?", "¿Podrías buscar el clima en Cali hoy?",
                                   "¿va a llover mañana?", "¿qué tiempo hace en Bogotá?"])
def test_el_clima_tiene_su_tool(texto):
    assert _tool(texto) == "clima"


@pytest.mark.parametrize("texto, lugar", [
    ("¿Podrías buscar el clima en Cali hoy?", "Cali"), ("¿cómo está el clima en Santa Marta mañana?", "Santa Marta"),
    ("¿va a llover hoy?", None), ("el clima de mañana", None),
])
def test_lugar_del_texto(texto, lugar):
    assert ws.lugar_del_texto(texto) == lugar


def test_notas_juntan_fuentes(ddgs, monkeypatch):
    import datetime as dt
    monkeypatch.setattr(ws.fuentes, "noticias", lambda *a, **k: [("Chelsea campeón", "ESPN", dt.date(2026, 7, 13))])
    monkeypatch.setattr(ws.fuentes, "wikipedia", lambda *a, **k: ("El Rubius", "Youtuber español."))
    ddgs.respuestas = {"news": [], "text": [{"title": "T", "body": "texto web"}]}
    salida = ws.handle_search_web({"query": "quién ganó el último mundial de clubes"})
    assert "[Noticia 2026-07-13] ESPN: Chelsea campeón" in salida and "texto web" in salida
    assert "today is" in salida
    salida = ws.handle_search_web({"query": "quién es el Rubius"})
    assert "[Wikipedia] El Rubius: Youtuber español." in salida


def test_titulares_y_no_encontre():
    resultado = ("SEARCH RESULTS for 'noticias de Cali' (today is 2026-12-12; prefer the most recent dates):\n"
                 "[Noticia 2026-12-12] El País Cali: Cierran la Avenida Sexta por obras del MIO\n"
                 "[Web] Alcaldía anuncia ciclovía nocturna: La Alcaldía de Cali anunció que el sábado...\n"
                 "[Web] Tercero: algo")
    assert ws.titulares(resultado) == ["Cierran la Avenida Sexta por obras del MIO", "Alcaldía anuncia ciclovía nocturna"]
    assert ws.dijo_no_encontre("No encontré información sobre eso.")
    assert ws.dijo_no_encontre("Lo siento, no hay datos.")
    assert not ws.dijo_no_encontre("En Cali cierran la Avenida Sexta; no hay desvíos.")


def test_paginas_se_pegan_a_su_nota(ddgs, monkeypatch):
    ddgs.respuestas = {"news": [], "text": [{"title": "T", "body": "línea", "href": "https://x.org/a"}]}
    monkeypatch.setattr(ws.paginas, "textos", lambda urls, timeout: {u: "Texto largo de la página. " * 10 for u in urls})

    class Ctx:
        config = {"busqueda_paginas": 1, "busqueda_paginas_chars": 100}
    salida = ws.handle_search_web({"query": "gatos"}, Ctx())
    assert "Texto largo de la página." in salida
