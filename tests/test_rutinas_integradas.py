"""J06 desde las entradas reales: tres días repitiendo una acción proponen una rutina; solo lo confirmado se lista."""
import datetime as dt
import time

import pytest

import tools
from core import preferencias
from tests.test_agent import agent, bot  # noqa: F401
from tools import rutinas


@pytest.fixture(scope="module", autouse=True)
def catalogo():
    from core.config import load_config
    tools.load_user_tools(load_config())


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(preferencias, "ARCHIVO", str(tmp_path / "pref.db"))


def _dia(n):
    return dt.datetime(2026, 12, 10 + n, 16, 0).timestamp()


def test_acciones_observables_y_las_demas_no():
    assert rutinas.accion_de("abrir_app", {"app": "Discord"}) == "abrir_app:discord"
    assert rutinas.accion_de("abrir_spotify", {}) == "abrir_spotify"
    assert rutinas.accion_de("system_shutdown", {}) is None and rutinas.accion_de("search_web", {"query": "x"}) is None


def test_tres_dias_proponen_una_vez_y_confirmar_la_vuelve_vigente():
    assert rutinas.proponer_rutina("abrir_spotify", {}, _dia(0)) is None
    assert rutinas.proponer_rutina("abrir_spotify", {}, _dia(1)) is None
    texto = rutinas.proponer_rutina("abrir_spotify", {}, _dia(2))
    assert "sueles abrir spotify por la tarde" in texto and "confirma la rutina" in texto
    assert rutinas.proponer_rutina("abrir_spotify", {}, _dia(3)) is None          # sin repetir
    assert preferencias.vigentes() == {}                                          # propuesta ≠ preferencia
    assert "Todavía no" in tools.execute_tool("mis_rutinas", {}, None)
    assert "anoté" in tools.execute_tool("confirmar_rutina", {}, None)
    assert preferencias.vigentes() == {"rutina:abrir_spotify": "tarde"}
    assert "abrir spotify" in tools.execute_tool("mis_rutinas", {}, None)


def test_rechazar_no_vuelve_a_proponer():
    for n in range(3):
        rutinas.proponer_rutina("abrir_spotify", {}, _dia(n))
    assert "no la anoto" in tools.execute_tool("rechazar_rutina", {}, None)
    assert rutinas.proponer_rutina("abrir_spotify", {}, _dia(4)) is None
    assert preferencias.vigentes() == {} and preferencias.pendientes() == []


def test_sin_propuesta_pendiente_confirmar_no_inventa_nada():
    assert "ninguna rutina" in tools.execute_tool("confirmar_rutina", {}, None)


def test_las_frases_llegan_a_los_tools():
    casos = {"confirma la rutina": "confirmar_rutina", "sí, anótala como rutina": "confirmar_rutina",
             "esa rutina no": "rechazar_rutina", "qué rutinas tengo": "mis_rutinas"}
    for frase, esperado in casos.items():
        m = tools.match_shortcut(frase, {})
        assert m and m[0] == esperado, frase
    for frase in ["mi rutina de ejercicio es larga", "cuál es la rutina de hoy"]:
        m = tools.match_shortcut(frase, {})
        assert not m or m[0] not in ("confirmar_rutina", "rechazar_rutina", "mis_rutinas"), frase


def test_el_agente_observa_lo_tuyo_y_no_lo_de_la_cola_ni_el_celular(agent, monkeypatch):  # noqa: F811
    b = bot(agent)
    dichos = []
    b.avisos = type("A", (), {"avisar": lambda self, t: dichos.append(t)})()
    hora = iter(_dia(n) for n in range(10))
    monkeypatch.setattr(preferencias.time, "time", lambda: next(hora))
    monkeypatch.setattr(agent.tools, "execute_tool", lambda n, args=None, context=None: "SAY::ok")
    for origen in ("COLA", "REMOTO", "COLA"):
        b.permisos.iniciar(origen)
        b.execute_action_and_get_result("abrir_spotify", {})
    assert dichos == [] and preferencias.pendientes() == []
    b.permisos.iniciar("sin identificar")
    for _ in range(3):
        b.execute_action_and_get_result("abrir_spotify", {})
    assert len(dichos) == 1 and "sueles abrir spotify" in dichos[0]
