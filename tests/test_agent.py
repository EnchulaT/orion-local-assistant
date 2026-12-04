"""agent.py se puede importar sin efectos (sin Ollama, micrófono ni GUI) y su turno se prueba con un
BotGUI sin __init__ y partes falsas."""
import importlib
import sys

import pytest


@pytest.fixture(scope="module")
def agent():
    import ollama
    llamadas = []
    viejo_show, viejo_list = ollama.show, ollama.list
    ollama.show = ollama.list = lambda *a, **k: llamadas.append(a) or (_ for _ in ()).throw(AssertionError)
    try:
        sys.modules.pop("agent", None)
        modulo = importlib.import_module("agent")
    finally:
        ollama.show, ollama.list = viejo_show, viejo_list
    assert llamadas == []                       # importar no habla con Ollama
    assert modulo.TOOLS == [] and modulo.SYSTEM_PROMPT == ""   # eso lo hace preparar()
    return modulo


class Vista:
    def __getattr__(self, nombre):
        return lambda *a, **k: None


def bot(agent, **atributos):
    b = agent.BotGUI.__new__(agent.BotGUI)
    b.vista = Vista()
    b.turn_latency = None
    b.dichos = []
    b._say = lambda texto, img_path=None, log_as_assistant=True: b.dichos.append(texto)
    b.wait_for_tts = lambda: None
    b.set_state = lambda *a, **k: None
    from core.charla import ModoCharla
    from core.turnos import PreguntaAbierta
    from core.turnos import Confirmacion
    b.confirmacion = Confirmacion()
    b.pregunta = PreguntaAbierta()
    b.charla = ModoCharla()
    b.__dict__.update(atributos)
    return b


def test_confirmacion_va_antes_que_todo(agent, monkeypatch):
    from core.turnos import Confirmacion
    b = bot(agent, confirmacion=Confirmacion())
    b.confirmacion.pedir("system_shutdown")
    ejecutadas = []
    monkeypatch.setattr(agent.tools.system_tools, "execute_confirmed_system_action",
                        lambda accion: ejecutadas.append(accion) or "Apagando.")
    b._turno_llm = lambda *a: pytest.fail("no debe llegar al LLM")
    b.chat_and_respond("sí, borra la memoria")      # aunque diga «borra la memoria», es la respuesta
    assert ejecutadas == ["system_shutdown"] and b.dichos == ["Apagando."]


def test_borrar_memoria_y_atajo(agent, monkeypatch):
    from core.turnos import Confirmacion
    b = bot(agent, confirmacion=Confirmacion(), session_memory=[{"role": "user", "content": "x"}],
            save_chat_history=lambda: None)
    b.chat_and_respond("BMO, olvida todo")
    assert b.session_memory == [] and b.dichos == ["Listo, borré la memoria."]

    llamados = []
    b._handle_tool_result = lambda nombre, args, texto, img_path=None: llamados.append((nombre, args))
    monkeypatch.setattr(agent.tools, "match_shortcut", lambda texto, config: ("get_time", {}))
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    b.chat_and_respond("qué hora es")
    assert llamados == [("get_time", {})]


def test_guarda_de_evidencia_responde_como_charla(agent, monkeypatch):
    from core.turnos import Confirmacion
    b = bot(agent, confirmacion=Confirmacion(), session_memory=[], permanent_memory=[{"role": "system"}],
            tools_supported=True, dicho_en_turno=[])
    import threading
    b.thinking_sound_active, b.interrupted = threading.Event(), threading.Event()
    respuestas = iter([([{"function": {"name": "abrir_spotify", "arguments": {}}}], None), (None, "¡Hola!")])
    b._stream_llm_to_tts = lambda *a, **k: next(respuestas)
    b._handle_tool_result = lambda *a, **k: pytest.fail("la guarda debía frenar el tool")
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    monkeypatch.setattr(agent.tools, "match_shortcut", lambda texto, config: None)
    monkeypatch.setattr(agent.tools, "tiene_evidencia", lambda nombre, texto: False)
    b.chat_and_respond("hola bmo")
    assert b.session_memory[-1] == {"role": "assistant", "content": "¡Hola!"}


def test_un_error_del_turno_no_corta_el_bucle(agent, monkeypatch):
    """Issue #1: si Ollama falla al resumir una búsqueda pedida por atajo, chat_and_respond no debe
    propagar la excepción (safe_main_execution terminaría su while y BMO dejaría de escuchar)."""
    import threading
    estados = []
    b = bot(agent, thinking_sound_active=threading.Event(), confirmacion=agent.Confirmacion())
    b.set_state = lambda estado, msg="", **k: estados.append((estado, msg))
    b.thinking_sound_active.set()

    def ollama_caido(*a, **k):
        raise ConnectionError("Ollama no responde")
    monkeypatch.setattr(agent.tools, "match_shortcut", lambda texto, config=None: ("deep_research", {"query": "x"}))

    llamadas = []
    monkeypatch.setattr(b, "_handle_tool_result", lambda *a, **k: llamadas.append(a) or ollama_caido(), raising=False)
    b.chat_and_respond("investiga sobre los pingüinos")      # no lanza
    assert llamadas, "el atajo debía llegar a _handle_tool_result"
    assert estados[-1][0] == agent.BotStates.ERROR
    assert not b.thinking_sound_active.is_set()


@pytest.mark.parametrize("encendido", [True, False])
def test_aviso_al_buscar(agent, monkeypatch, encendido):
    """Con "aviso_busqueda", search_web encola «Déjame buscar eso» (sin repetir); otros tools no."""
    import threading
    monkeypatch.setitem(agent.CURRENT_CONFIG, "aviso_busqueda", encendido)
    monkeypatch.setattr(agent.tools, "execute_tool", lambda *a, **k: "SEARCH_EMPTY")
    b = bot(agent, tts_queue=[], tts_queue_lock=threading.Lock(), thinking_sound_active=threading.Event(),
            _ultima_frase_busqueda=None)
    b.execute_action_and_get_result("search_web", {"query": "gatos"})
    b.execute_action_and_get_result("search_web", {"query": "perros"})
    b.execute_action_and_get_result("get_time")
    if encendido:
        assert len(b.tts_queue) == 2 and b.tts_queue[0] != b.tts_queue[1]
        assert set(b.tts_queue) <= set(agent.FRASES_BUSQUEDA)
    else:
        assert b.tts_queue == []


def test_varias_ordenes_se_ejecutan_en_orden(agent, monkeypatch):
    from core.turnos import Confirmacion
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    monkeypatch.setattr(agent.tools, "match_varios",
                        lambda texto, config=None: [("get_time", {}), ("battery_status", {})])
    hechas = []
    b = bot(agent, confirmacion=Confirmacion())
    b._handle_tool_result = lambda nombre, args, texto: hechas.append(nombre)
    b._turno_llm = lambda *a: pytest.fail("no debe llegar al LLM")
    b.chat_and_respond("¿qué hora es y cuánta batería me queda?")
    assert hechas == ["get_time", "battery_status"]


def test_ver_pantalla_responde_con_vision(agent, monkeypatch):
    monkeypatch.setattr(agent.pantalla, "capturar", lambda: "/tmp/bmo-pantalla.png")
    vistas = []
    b = bot(agent, session_memory=[], save_chat_history=lambda: None)
    b.execute_action_and_get_result = lambda nombre, args=None: "SCREEN_CAPTURE_TRIGGERED"
    b._responder_con_vision = lambda texto, ruta, es_pantalla=False: vistas.append((texto, ruta, es_pantalla))
    b._handle_tool_result("ver_pantalla", {}, "¿qué hay en mi pantalla?")
    assert vistas == [("¿qué hay en mi pantalla?", "/tmp/bmo-pantalla.png", True)]
    monkeypatch.setattr(agent.pantalla, "capturar", lambda: None)
    b._handle_tool_result("ver_pantalla", {}, "¿qué hay en mi pantalla?")
    assert b.dichos == ["No pude ver la pantalla."]



def test_pregunta_abierta_se_contesta_sin_pasar_por_atajos(agent):
    b = bot(agent)
    b.preguntar(lambda texto: f"Anotado: {texto}.")
    b._turno_atajo = lambda *a: pytest.fail("la respuesta no es una orden")
    b.chat_and_respond("comprar pilas")
    assert b.dichos == ["Anotado: comprar pilas."] and not b.pregunta.pendiente()


def test_pregunta_ignorada_sigue_el_camino_normal(agent):
    b = bot(agent)
    b.preguntar(lambda texto: False)
    llegaron = []
    b._turno_atajo = lambda texto, img: llegaron.append(texto) or True
    b.chat_and_respond("prende la tele")
    assert llegaron == ["prende la tele"]
