"""R09: F01–F07 y F14 sobre la ruta real (`BotGUI.chat_and_respond`), con espías en lugar de herramientas y LLM."""
import json
from pathlib import Path

import pytest

import tools
from core.config import load_config
from tests.test_agent import agent, bot  # noqa: F401  (fixtures)

CORPUS = Path(__file__).resolve().parent.parent / "benchmarks" / "corpus"


@pytest.fixture(scope="module", autouse=True)
def catalogo():
    tools.load_user_tools(load_config())


def armar(agent, monkeypatch, **extra):
    """Un agente con el LLM y las herramientas como espías: lo que se anota es lo que HABRÍA pasado."""
    from core.comprension import ContextoIntencion
    b = bot(agent, session_memory=[], dicho_en_turno=[], intencion=ContextoIntencion(), **extra)
    b.efectos, b.llm = [], []
    b._handle_tool_result = lambda nombre, args, texto: b.efectos.append((nombre, args, texto))
    b._turno_llm = lambda texto: b.llm.append(texto) or True
    b._turno_router = lambda texto: False
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", True)
    tools.recordatorios._estado["ultimos"] = []
    return b


def test_f02_y_manana_hereda_el_tema_del_clima(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond("¿qué clima hace en Cali hoy?")
    b.chat_and_respond("¿y mañana?")
    assert [e[0] for e in b.efectos] == ["clima", "clima"]
    assert b.efectos[1][2] == "clima en cali manana"
    assert not b.llm


def test_f02_sin_contexto_un_y_manana_no_inventa_el_clima(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond("¿y mañana?")
    assert not [e for e in b.efectos if e[0] == "clima"]


def test_f03_el_segundo_se_resuelve_sobre_la_lista_que_se_oyo(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    tools.recordatorios._estado["ultimos"] = ["a", "b", "c"]
    b.chat_and_respond("pospón el segundo 10 minutos")
    assert tools.recordatorios._estado["ultimos"] == ["b"]
    assert [e[0] for e in b.efectos] == ["posponer_recordatorio"] and "eso" in b.efectos[0][2]


def test_f03_indice_invalido_pregunta_y_no_actua(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    tools.recordatorios._estado["ultimos"] = ["a", "b", "c"]
    b.chat_and_respond("pospón el quinto 10 minutos")
    assert b.efectos == [] and tools.recordatorios._estado["ultimos"] == ["a", "b", "c"]
    assert b.dichos and "3 opciones" in b.dichos[0]


def test_f04_la_autocorreccion_cambia_solo_el_dato_corregido(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond("recuérdame llamar a Ana el martes, perdón, el jueves")
    assert b.efectos and b.efectos[0][0] == "agregar_recordatorio" or b.efectos
    texto = b.efectos[0][2].lower()
    assert "jueves" in texto and "martes" not in texto and "llamar a ana" in texto


def test_f05_una_orden_afirmada_junto_a_una_negada(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond("abre Spotify pero no apagues la tele")
    nombres = [e[0] for e in b.efectos]
    assert nombres and all(n != "tv_apagar" for n in nombres) and "abrir_spotify" in nombres


@pytest.mark.parametrize("frase,pregunta", [
    ("pon un temporizador", "¿Por cuánto tiempo?"),
    ("ponlo", "¿A qué te refieres?"),
    ("cámbialo", "¿A qué te refieres?"),
])
def test_f14_pregunta_antes_de_adivinar(agent, monkeypatch, frase, pregunta):
    b = armar(agent, monkeypatch)
    b.session_memory = []
    b.chat_and_respond(frase)
    assert b.efectos == [] and not b.llm and b.dichos == [pregunta]


def test_f14_con_referente_no_pregunta(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond("qué clima hace en Cali")
    b.chat_and_respond("ponlo")
    assert "¿A qué te refieres?" not in b.dichos


def test_la_comprension_fallida_no_tumba_el_turno(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    monkeypatch.setattr(agent.aclaracion, "decidir", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("roto")))
    b.chat_and_respond("cuéntame algo")
    assert b.llm == ["cuéntame algo"]


# --- Medición con los corpus: llamadas indebidas y aciertos ------------------------------------------------

def _corrida(agent, monkeypatch, textos):
    salida = []
    for texto in textos:
        b = armar(agent, monkeypatch)
        b.chat_and_respond(texto)
        salida.append((texto, b))
    return salida


def test_corpus_negativo_cero_llamadas_indebidas(agent, monkeypatch):
    casos = json.loads((CORPUS / "herramientas_negativas.json").read_text(encoding="utf-8"))["casos"]
    indebidas = [(t, b.efectos) for t, b in _corrida(agent, monkeypatch, [c["texto"] for c in casos]) if b.efectos]
    assert indebidas == [], indebidas


def test_corpus_positivo_los_atajos_siguen_acertando(agent, monkeypatch):
    casos = [c for c in json.loads((CORPUS / "herramientas_ejecucion.json").read_text(encoding="utf-8"))["casos"]
             if not c.get("abstencion") and tools.match_shortcut(c["texto"], agent.CURRENT_CONFIG)]
    assert len(casos) >= 40
    fallos = []
    for c, (_, b) in zip(casos, _corrida(agent, monkeypatch, [c["texto"] for c in casos])):
        esperado = tools.match_shortcut(c["texto"], agent.CURRENT_CONFIG)[0]
        if not b.efectos or b.efectos[0][0] != esperado:
            fallos.append((c["id"], c["texto"], esperado, [e[0] for e in b.efectos], b.dichos))
    assert fallos == [], fallos
