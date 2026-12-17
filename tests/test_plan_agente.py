"""R10: varias peticiones en una frase = un plan que corre por la ruta real del agente (`_turno_plan`), con la
puerta única de permisos en cada paso, verificación de efectos y resumen de lo que faltó."""
import pytest

import tools
from core.config import load_config
from tests.test_agent import agent, bot  # noqa: F401  (fixtures)

FRASE = "Abre Spotify y YouTube, luego dime la hora y averigua qué programas están gastando más memoria."


@pytest.fixture(scope="module", autouse=True)
def catalogo():
    tools.load_user_tools(load_config())


def armar(agent, monkeypatch, fallan=(), resultado="SAY::ok", **extra):
    """Agente con la ruta real de herramientas, pero los handlers son espías (`b.hechos` = efectos observados)."""
    import threading
    from core.comprension import ContextoIntencion
    b = bot(agent, session_memory=[], dicho_en_turno=[], intencion=ContextoIntencion(), plan_pendiente=None,
            thinking_sound_active=threading.Event(), permanent_memory=[{"role": "system"}], tools_supported=True,
            _fallo=False, **extra)
    b.hechos, b.llm = [], []
    b._cerrar_turno = lambda *a, **k: None
    b._turno_llm = lambda texto: b.llm.append(texto) or True
    b._turno_router = lambda texto: False
    b.permisos.verificar = lambda: True

    def handler(nombre, args=None, context=None):
        b.hechos.append(nombre)
        return "INVALID_ACTION" if nombre in fallan else resultado
    monkeypatch.setattr(agent.tools, "execute_tool", handler)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", True)
    tools.recordatorios._estado["ultimos"] = []
    return b


def test_la_frase_obligatoria_son_cuatro_pasos_y_el_diagnostico_va_a_la_cola(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond(FRASE)
    assert b.hechos == ["abrir_spotify", "open_youtube", "get_time", "encargar"] and not b.llm
    assert b.acciones[-1]["nombre"] == "encargar"
    assert b.acciones[-1]["args"]["tarea"] == "averigua qué programas están gastando más memoria"


def test_fallo_intermedio_bloquea_a_los_dependientes_y_lo_dice(agent, monkeypatch):
    b = armar(agent, monkeypatch, fallan=("abrir_spotify",))
    b.chat_and_respond(FRASE)
    assert b.hechos == ["abrir_spotify", "open_youtube"]                 # «luego…» dependía de la primera tanda
    assert any("Hice 1 de 4" in d and "Faltó" in d for d in b.dichos), b.dichos


def test_un_fallo_no_frena_a_los_independientes(agent, monkeypatch):
    b = armar(agent, monkeypatch, fallan=("get_time",))
    b.chat_and_respond(FRASE)
    assert b.hechos == ["abrir_spotify", "open_youtube", "get_time", "encargar"]
    assert any("Hice 3 de 4" in d and "decir la hora" in d for d in b.dichos), b.dichos


def test_permiso_denegado_en_un_paso_no_ejecuta_ni_continua(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.permisos = agent.Permisos({}, pantalla=lambda *a: False)
    b.permisos.verificar = lambda: False
    b.chat_and_respond("abre firefox y luego dime la hora")
    assert b.hechos == []                                                 # abrir_app denegado: no corre nada
    assert any("Cancelé" in d for d in b.dichos), b.dichos


def test_cancelar_entre_pasos_deja_lo_hecho_y_anota_lo_pendiente(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    original = agent.tools.execute_tool

    def y_luego_interrumpe(nombre, args=None, context=None):
        r = original(nombre, args, context)
        if nombre == "open_youtube":
            b.interrupted.set()                                           # barge-in a mitad del plan
        return r
    monkeypatch.setattr(agent.tools, "execute_tool", y_luego_interrumpe)
    b.chat_and_respond(FRASE)
    assert b.hechos == ["abrir_spotify", "open_youtube"]
    assert b.plan_pendiente is not None
    assert [p.estado for p in b.plan_pendiente[0].plan.pasos] == ["hecho", "hecho", "cancelado", "cancelado"]


def test_correccion_cambia_solo_lo_pendiente_y_no_repite_lo_hecho(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    original = agent.tools.execute_tool

    def interrumpe_tras_spotify(nombre, args=None, context=None):
        r = original(nombre, args, context)
        if nombre == "abrir_spotify":
            b.interrupted.set()
        return r
    monkeypatch.setattr(agent.tools, "execute_tool", interrumpe_tras_spotify)
    b.chat_and_respond("abre Spotify y luego dime la hora")
    assert b.hechos == ["abrir_spotify"]
    ejecucion = b.plan_pendiente[0]
    ejecucion._cancelado = False                                          # la corrección reanuda el plan
    for p in ejecucion.plan.pasos:
        if p.estado == "cancelado":
            p.estado = "pendiente"
    b.interrupted.clear()
    b.chat_and_respond("mejor abre Spotify y YouTube")
    assert b.hechos.count("abrir_spotify") == 1 and "open_youtube" in b.hechos and "get_time" not in b.hechos


def test_lo_que_no_se_entiende_se_dice_y_lo_entendido_se_hace(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    b.chat_and_respond("abre Spotify, abre YouTube y luego glorbo zanzibar")
    assert b.hechos == ["abrir_spotify", "open_youtube"]
    assert any("No entendí" in d and "glorbo zanzibar" in d for d in b.dichos), b.dichos


@pytest.mark.parametrize("frase", [
    "busca perros y gatos", "abre Spotify", "qué hora es", "dijiste abre Spotify y abre YouTube",
    "no abras Spotify ni YouTube", "mi jefa dijo: «abre Spotify y abre YouTube»",
])
def test_una_sola_orden_o_una_mencion_no_arma_plan(agent, monkeypatch, frase):
    b = armar(agent, monkeypatch)
    planes_armados = []
    b._iniciar_plan = lambda *a, **k: planes_armados.append(a) or True
    b.chat_and_respond(frase)
    assert planes_armados == [] and b.plan_pendiente is None
    assert len(b.hechos) <= 1                                         # una orden suelta, o ninguna si era una mención


def test_cada_paso_pasa_por_la_puerta_de_r08(agent, monkeypatch):
    b = armar(agent, monkeypatch)
    vistos = []
    original = b.permisos.autorizar
    b.permisos.autorizar = lambda n, a, e, c: vistos.append(n) or original(n, a, e, c)
    b.chat_and_respond(FRASE)
    assert vistos == ["abrir_spotify", "open_youtube", "get_time", "encargar"]
