"""Frases de los logs del 12-dic que el router elegía mal; ahora las atrapa un atajo."""
import pytest

import tools
from tools.apps import limpiar_pedido, handle_abrir_app
from tools.loader import load_user_tools

load_user_tools({})          # tv_apagar vive en tools/mis_tools/control_tv.py


@pytest.mark.parametrize("frase, tool", [
    ("Paga el televisor", "tv_apagar"),
    ("al modo charla por favor", "activar_charla"),
    ("Podrías desactivar el modo charla, por favor", "terminar_charla"),
    ("Apaga el modo habla", "terminar_charla"),
    ("Ocúltate", "esconder_culebrita"),
    ("BMO, aparece", "mostrar_culebrita"),
    ("Podrías quitar los recortatorios de entrenar", "quitar_recordatorios"),
])
def test_atajos_nuevos(frase, tool):
    hit = tools.match_shortcut(frase, {})
    assert hit and hit[0] == tool


def test_no_te_escondas_no_es_una_orden():
    hit = tools.match_shortcut("no te escondas de mí", {})
    assert not hit or hit[0] != "esconder_culebrita"


@pytest.mark.parametrize("texto", [
    "Cuando digo prende la tele, ¿qué entiendes?",
    "Orión, cuando te diga enciende el televisor y abre Spotify",
    "Si yo te dijera prende la tele",
])
def test_mencionar_una_orden_no_enciende_la_tv(texto):
    assert tools.registry.es_mencion(texto)
    assert len(tools.partir_ordenes(texto)) == 1
    assert tools.match_shortcut(texto, {}) is None
    assert tools.registry.validar_propuesta("tv_encender", {}, texto, tools.get_tools()) is None


def test_orden_directa_con_orion():
    assert tools.match_shortcut("Orión, enciende el televisor", {})[0] == "tv_encender"


def test_limpiar_pedido_de_app():
    assert limpiar_pedido("por favor Google") == "Google"
    assert limpiar_pedido("Ma Discord") == "Discord"
    assert limpiar_pedido("la calculadora, porfa") == "calculadora"


def test_abre_google_abre_la_pagina(monkeypatch):
    abiertas = []
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", abiertas.append)
    assert handle_abrir_app({"app": "por favor Google"}).startswith("SAY::")
    assert abiertas == ["https://www.google.com"]


def test_culebrita_sin_vista_no_falla():
    from tools.culebrita import _mostrar

    class Vista:
        def __init__(self):
            self.visible = None

        def mostrar(self, v):
            self.visible = v

    class Ctx:
        vista = Vista()
    assert _mostrar(Ctx, False) == "SILENCIO" and Ctx.vista.visible is False
    assert "no tengo" in _mostrar(object(), True).lower()


def test_log_del_12_dic_segunda_tanda():
    from core.alucinaciones import es_alucinacion
    assert not es_alucinacion("Podrías ver qué, qué, qué proceso se está ejecutando")
    assert es_alucinacion("gracias gracias gracias")
    hit = tools.match_shortcut("quitar el pendiente de vida universitaria y el de la pantalla de mi hermano", {})
    assert hit[0] == "quitar_recordatorios"
    assert tools.match_shortcut("Por favor, puedes ayudarme a quitar unos pendientes", {})[0] == "quitar_recordatorios"


def test_buscar_recordatorio_con_palabras_parecidas(tmp_path):
    from core.recordatorios import Almacen, Recordatorio
    a = Almacen(str(tmp_path / "r.json"))
    a.agregar(Recordatorio(texto="reentrenar a Vimo", cuando=None))
    a.agregar(Recordatorio(texto="comprar leche", cuando=None))
    assert a.buscar("entrenar a Bimo").texto == "reentrenar a Vimo"
    assert a.buscar("pagar la luz") is None


@pytest.mark.parametrize("frase", [
    "averigua qué programas gastan más memoria y me avisas",
    "averigua cuánto espacio queda en disco y luego me cuentas",
    "revisa la memoria y después me dices",
])
def test_encargo_completo(frase):
    assert tools.partir_ordenes(frase) == [frase]
    assert tools.match_shortcut(frase) == ("encargar", {"tarea": frase.split(" y ")[0]})


@pytest.mark.parametrize("frase", ["¿Cómo está el computador?", "cómo va mi portátil"])
def test_consulta_estado(frase):
    assert tools.match_shortcut(frase)[0] == "estado_pc"


@pytest.mark.parametrize("frase", [
    "¿qué puedo hacer un domingo lluvioso en casa?",
    "¿puedes recomendarme una película de ciencia ficción?",
    "quiero saber… cómo preparar un buen café",
    "dame ideas para una tarde con amigos",
    "dame una idea… para ordenar mis libros",
])
def test_consejos_no_implican_consultas(frase):
    for nombre in ("listar_recordatorios", "search_web", "deep_research"):
        assert tools.registry.validar_propuesta(nombre, {"query": frase}, frase, tools.get_tools()) is None


@pytest.mark.parametrize("texto", [
    "Intenta pagar el televisor otra vez a ver",
    "Me dijo prende la tele",
    "¿Está prendida la tele?",
    "¿Cómo se puede apagar la tele?",
])
def test_televisor_sin_orden_clara(texto):
    assert tools.match_shortcut(texto, {}) is None
    for accion in ("tv_encender", "tv_apagar"):
        assert tools.registry.validar_propuesta(accion, {}, texto, tools.get_tools()) is None


def test_router_no_invierte_orden_tv():
    validar = tools.registry.validar_propuesta
    texto = "¿Podrías encender la televisión?"
    assert validar("tv_encender", {}, texto, tools.get_tools()) == ("tv_encender", {})
    assert validar("tv_apagar", {}, texto, tools.get_tools()) is None
    assert validar("tv_encender", {}, "Apaga la tele", tools.get_tools()) is None
