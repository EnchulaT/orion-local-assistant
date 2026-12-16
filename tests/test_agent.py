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
    import threading
    b.vista = Vista()
    b.permisos = agent.Permisos({}, pantalla=lambda *args: True)
    b.acciones = []
    b.trabajos = None
    b._cancelada = False
    b.interrupted = threading.Event()
    b.turn_latency = None
    b.dichos = []
    b._say = lambda texto, log_as_assistant=True: b.dichos.append(texto)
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
    b.chat_and_respond("sí, borra la memoria")
    assert not ejecutadas and b.dichos == ["Listo, cancelado."]
    b.dichos.clear()
    b.confirmacion.pedir("system_shutdown")
    b.chat_and_respond("sí, apágalo")
    assert ejecutadas == ["system_shutdown"] and b.dichos == ["Apagando."]


def test_borrar_memoria_y_atajo(agent, monkeypatch):
    from core.turnos import Confirmacion
    b = bot(agent, confirmacion=Confirmacion(), session_memory=[{"role": "user", "content": "x"}],
            save_chat_history=lambda: None)
    b.chat_and_respond("BMO, olvida todo")
    assert b.session_memory == [] and b.dichos == ["Listo, borré la memoria."]

    llamados = []
    b._handle_tool_result = lambda nombre, args, texto: llamados.append((nombre, args))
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
    hechas = []
    b = bot(agent, confirmacion=Confirmacion())
    b._handle_tool_result = lambda nombre, args, texto: hechas.append(nombre)
    b._turno_llm = lambda *a: pytest.fail("no debe llegar al LLM")
    b.chat_and_respond("¿qué hora es y cuánta batería me queda?")
    assert hechas == ["get_time", "battery_status"]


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
    b._turno_atajo = lambda texto: llegaron.append(texto) or True
    b.chat_and_respond("prende la tele")
    assert llegaron == ["prende la tele"]


class _RouterFalso:
    def __init__(self, tool, args):
        self.tool, self.args = tool, args

    def elegir(self, texto):
        return self.tool, self.args, 0.0


def _bot_con_router(agent, monkeypatch, router):
    import threading
    from core.turnos import Confirmacion
    b = bot(agent, confirmacion=Confirmacion(), session_memory=[], permanent_memory=[{"role": "system"}],
            tools_supported=True, dicho_en_turno=[], router=router)
    b.thinking_sound_active, b.interrupted = threading.Event(), threading.Event()
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    monkeypatch.setattr(agent.tools, "match_shortcut", lambda texto, config: None)
    return b


def test_router_quita_argumentos_que_la_tool_no_tiene(agent, monkeypatch):
    b = _bot_con_router(agent, monkeypatch, _RouterFalso("tv_subir_volumen", {"nivel": 5, "cantidad": 2}))
    monkeypatch.setattr(agent, "TOOLS", [{"function": {"name": "tv_subir_volumen",
                                                       "parameters": {"properties": {"cantidad": {}}}}}])
    llamadas = []
    b._handle_tool_result = lambda nombre, args, texto: llamadas.append((nombre, args))
    b.chat_and_respond("sube el volumen de la tele cinco")
    assert llamadas == [("tv_subir_volumen", {"cantidad": 5})]


def test_router_sin_tool_charla_sin_tools_ni_few_shots(agent, monkeypatch):
    b = _bot_con_router(agent, monkeypatch, _RouterFalso(None, {}))
    monkeypatch.setattr(agent, "TOOL_FEW_SHOT", [{"role": "user", "content": "ejemplo de tool"}])
    pedidos = []
    b._stream_llm_to_tts = lambda modelo, mensajes, opciones, **k: pedidos.append((mensajes, k)) or (None, "¡Hola!")
    b.chat_and_respond("qué opinas de los gatos")
    mensajes, k = pedidos[0]
    assert "tools_arg" not in k and {"role": "user", "content": "ejemplo de tool"} not in mensajes
    assert b.session_memory[-1] == {"role": "assistant", "content": "¡Hola!"}


def test_memoria_larga_al_caso_y_guardado_despues(agent, monkeypatch, tmp_path):
    from core import memoria_larga
    ruta = tmp_path / "m.db"
    memoria_larga.recordar("Su gata se llama Luna", ruta, origen="auto")
    monkeypatch.setattr(memoria_larga, "ARCHIVO", str(ruta))
    monkeypatch.setattr(memoria_larga.buscar, "__defaults__", (3, str(ruta)))
    monkeypatch.setitem(agent.CURRENT_CONFIG, "memoria_larga", True)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "memoria_auto", True)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "memoria_buscar_n", 3)
    b = _bot_con_router(agent, monkeypatch, _RouterFalso(None, {}))
    pedidos, guardados = [], []
    b._stream_llm_to_tts = lambda modelo, mensajes, opciones, **k: pedidos.append(mensajes) or (None, "Qué lindo.")
    monkeypatch.setattr(agent.memoria_auto, "guardar_en_segundo_plano",
                        lambda texto, llamar: guardados.append(texto))
    b.chat_and_respond("mi gata está dormida")
    assert "Luna" in pedidos[0][-1]["content"]                   # el LLM ve el dato
    assert b.session_memory[-2] == {"role": "user", "content": "mi gata está dormida"}   # se guarda limpio
    assert guardados == ["mi gata está dormida"]                 # después de responder


def test_aviso_toca_el_ding_dong_antes_de_encolar_el_texto(agent, monkeypatch):
    import threading
    orden = []
    b = bot(agent, tts_queue=[], tts_queue_lock=threading.Lock())
    monkeypatch.setitem(agent.CURRENT_CONFIG, "aviso_ding_dong", True)
    monkeypatch.setattr(agent.fast_tts, "tocar_ding_dong", lambda ctx: orden.append(("ding", list(b.tts_queue))))
    b._decir_aviso("¡Se acabó el timer!")
    assert orden == [("ding", [])]               # cuando sonó el timbre, la voz aún no estaba en cola
    assert b.tts_queue == ["¡Se acabó el timer!"]


def test_varias_ordenes_cada_pedazo_por_el_router(agent, monkeypatch):
    class Router:
        def elegir(self, texto):
            if "volumen" in texto:
                return "tv_volumen", {"nivel": 0}, 0.1
            if "apágalo en la tele" in texto:
                return "tv_apagar", {}, 0.1
            return None, {}, 0.1
    b = _bot_con_router(agent, monkeypatch, Router())
    monkeypatch.setattr(agent.tools.registry, "match_shortcut", lambda texto, config=None: None)
    monkeypatch.setattr(agent, "TOOLS", [{"function": {"name": n, "parameters": {"properties": {"nivel": {}}}}}
                                         for n in ("tv_volumen", "tv_apagar")])
    llamadas = []
    b._handle_tool_result = lambda nombre, args, texto: llamadas.append((nombre, args, texto))
    b.chat_and_respond("Baja el volumen de la tele a cero y luego apágalo")
    assert llamadas == [("tv_volumen", {"nivel": 0}, "Baja el volumen de la tele a cero"),
                        ("tv_apagar", {}, "apágalo en la tele")]


def test_varias_ordenes_si_un_pedazo_no_tiene_tool_va_la_frase_entera(agent, monkeypatch):
    class Router:
        def elegir(self, texto):
            return ("search_web", {"query": texto}, 0.1) if texto.startswith("busca") else (None, {}, 0.1)
    b = _bot_con_router(agent, monkeypatch, Router())
    monkeypatch.setattr(agent.tools.registry, "match_shortcut", lambda texto, config=None: None)
    monkeypatch.setattr(agent, "TOOLS", [{"function": {"name": "search_web",
                                                       "parameters": {"properties": {"query": {}}}}}])
    llamadas = []
    b._handle_tool_result = lambda nombre, args, texto: llamadas.append((nombre, texto))
    b.chat_and_respond("busca noticias, cuéntame un chiste")
    assert llamadas == [("search_web", "busca noticias, cuéntame un chiste")]


def test_medicion_interrupcion_conserva_detector_sin_arrastrarlo(agent):
    from types import SimpleNamespace
    datos = {"activas": ["wakeword_oriel"], "puntajes": {"wakeword_oriel": 0.91}}
    feeder = SimpleNamespace(disparo=datos)
    b = bot(agent, barge_watcher=SimpleNamespace(motivo="wakeword", wake_feeder=feeder))
    b._iniciar_medicion("BARGE")
    feeder.disparo = {}
    assert b._disparo_turno == datos
    b._iniciar_medicion("PTT")
    assert b._disparo_turno is None


@pytest.mark.parametrize("respuesta, esperado", [
    ("Sí, por favor", "open_youtube"), ("mejor cursos gratuitos", "search_web"), ("no gracias", None),
])
def test_oferta_aprender_espera_decision(agent, monkeypatch, respuesta, esperado):
    monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", True)
    b = bot(agent)
    acciones = []
    b.execute_action_and_get_result = lambda nombre, args: acciones.append((nombre, args)) or "SAY::Listo."
    b._handle_tool_result = lambda nombre, args, texto: acciones.append((nombre, args))
    b.chat_and_respond("Estoy pensando en aprender a tocar guitarra.")
    assert b.dichos == ["¡Excelente! ¿Quieres que busque tutoriales para aprender a tocar guitarra en YouTube?"]
    assert b.pregunta.pendiente() and not acciones
    b.chat_and_respond(respuesta)
    assert not b.pregunta.pendiente()
    assert [a[0] for a in acciones] == ([esperado] if esperado else [])
    if acciones:
        assert "aprender a tocar guitarra" in acciones[0][1]["query"]


def test_oferta_sin_red_y_otra_orden(agent, monkeypatch):
    b = bot(agent)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", False)
    assert not b._turno_aprendizaje("quiero aprender francés")
    monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", True)
    assert not b._turno_aprendizaje("quiero aprender francés pero no tengo tiempo")
    b.chat_and_respond("quiero aprender francés")
    llegaron = []
    b._turno_atajo = lambda texto: llegaron.append(texto) or True
    b.chat_and_respond("qué hora es")
    assert llegaron == ["qué hora es"] and not b.pregunta.pendiente()


def test_saludo_y_gustos_de_orion(agent):
    b = bot(agent, session_memory=[], dicho_en_turno=[])
    b.chat_and_respond("Hola, ¿cómo estás?")
    assert "Muy bien" in b.dichos[0] and "qué necesitas" in b.dichos[0]
    prompts = []
    b._conversar = lambda mensajes, *_: prompts.append(mensajes[-1]["content"]) or "Prefiero el cine."
    for texto in ("¿Qué opinas de los gatos?", "¿Tú qué harías un domingo lluvioso en Cali?",
                  "¿Qué es lo que más te gusta de hablar conmigo?"):
        b.chat_and_respond(texto)
    assert len(prompts) == 3 and all("primera persona" in p for p in prompts)


def test_curiosidad_usa_gusto_local_y_espera_respuesta(agent, monkeypatch, tmp_path):
    ruta = tmp_path / "memoria.db"
    monkeypatch.setattr(agent.memoria_larga, "ARCHIVO", ruta)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "memoria_larga", True)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", True)
    for dato in ["Me interesa la astronomía", "me gusta el béisbol", "no me gusta el béisbol", "vivo en Cali"]:
        agent.memoria_larga.recordar(dato, ruta)
    b = bot(agent, session_memory=[], dicho_en_turno=[])
    prompts, acciones = [], []
    b._conversar = lambda mensajes, *_: prompts.append(mensajes[-1]["content"]) or "Un dato del espacio."
    b.execute_action_and_get_result = lambda *args: acciones.append(args) or "SAY::Listo."
    b.chat_and_respond("Estoy aburrida, cuéntame algo interesante")
    assert "astronomía" in prompts[0] and "Cali" not in prompts[0]
    assert b.pregunta.pendiente() and not acciones
    b.chat_and_respond("sí")
    assert acciones == [("open_youtube", {"query": "curiosidades sobre la astronomía"})]


class _Avisos:
    def __init__(self):
        self.inicios = 0

    def empezar_turno(self):
        self.inicios += 1


class _Recordatorios:
    def __init__(self):
        self.llamadas = 0

    def usuario_hablo(self):
        self.llamadas += 1


class _Transcriptor:
    def __init__(self, texto):
        self.texto, self.ultimo_motor, self.descartes = texto, "stub", 0

    def transcribir(self, audio):
        return self.texto

    def descartar_oyente(self):
        self.descartes += 1


def _bot_para_disparo(agent, monkeypatch, trigger, audio, texto, *,
                      voz_puerta=None, aceptar_voz=True, aceptar_charla=True):
    avisos, recordatorios = _Avisos(), _Recordatorios()
    b = bot(agent, avisos=avisos, recordatorios=recordatorios, transcriptor=_Transcriptor(texto),
            barge_watcher=None)
    b.procesados = []
    b.chat_and_respond = lambda t: b.procesados.append(t)
    b._iniciar_medicion = lambda *a: None
    b._cerrar_medicion = lambda *a, **k: None
    b._iniciar_oyente_cola = lambda: None
    b.record_voice_adaptive = lambda **k: audio
    b._barge_confirm_ms = lambda: 0.0
    b._aceptar_voz_puerta = lambda ruta: aceptar_voz
    b._aceptar_en_charla = lambda ruta, t: aceptar_charla
    monkeypatch.setitem(agent.CURRENT_CONFIG, "guardar_turnos_dir", "")
    monkeypatch.setitem(agent.CURRENT_CONFIG, "voz_puerta_min", voz_puerta)
    return b, avisos, recordatorios


def test_d05_usuario_hablo_espera_voz_valida(agent, monkeypatch):
    casos = [
        ("silencio", "WAKE", None, "", dict(voz_puerta=None), 0),
        ("rechazo de voz", "WAKE", "turno.wav", "hola", dict(voz_puerta=0.5, aceptar_voz=False), 0),
        ("eco de charla", "CHARLA", "eco.wav", "esto repite lo que dijo Orión",
         dict(voz_puerta=None, aceptar_charla=False), 0),
        ("transcripción basura", "WAKE", "eco.wav", "Suscríbete al canal", dict(voz_puerta=None), 0),
        ("voz válida", "WAKE", "voz.wav", "¿qué hora es?", dict(voz_puerta=0.5, aceptar_voz=True), 1),
    ]
    for nombre, trigger, audio, texto, opciones, esperadas in casos:
        b, avisos, recordatorios = _bot_para_disparo(
            agent, monkeypatch, trigger, audio, texto, **opciones)
        b._procesar_disparo(trigger, None)
        assert recordatorios.llamadas == esperadas, nombre
        assert avisos.inicios == 1, nombre
        if nombre == "rechazo de voz":
            assert b.transcriptor.descartes == 1
        if nombre == "voz válida":
            assert b.procesados == ["¿qué hora es?"]
        else:
            assert b.procesados == []


def test_d06_agenda_conserva_seguimiento_y_cambia_de_tema_sin_escrituras(agent, monkeypatch, tmp_path):
    import datetime as dt
    from core.recordatorios import Almacen
    rec = agent.tools.recordatorios
    almacen = Almacen(str(tmp_path / "recordatorios.json"))
    monkeypatch.setitem(rec._estado, "almacen", almacen)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    ahora = dt.datetime.now()
    rec.handle_crear({"texto": "Recuérdame mañana a las 9 comprar pan"}, ahora=ahora)
    rec.handle_crear({"texto": "agrega pagar la luz a mis pendientes"}, ahora=ahora)
    antes = len(almacen.activos())
    b = bot(agent, session_memory=[], dicho_en_turno=[])
    b.charla_acks = []
    b._turno_llm = lambda texto: b.charla_acks.append(texto) or True

    b.chat_and_respond("¿Qué tengo pendiente?")
    assert b.contexto_agenda == {"tema": "agenda", "periodo": "todo"}
    b.chat_and_respond("Seguro")                    # interjección: no cambia el tema
    assert b.charla_acks == ["Seguro"] and b.contexto_agenda == {"tema": "agenda", "periodo": "todo"}
    b.chat_and_respond("¿Y mañana?")
    assert b.contexto_agenda == {"tema": "agenda", "periodo": "manana"}
    assert "comprar pan" in b.dichos[-1] and "pagar la luz" not in b.dichos[-1]

    b.chat_and_respond("¿Qué hora es?")             # cambio de tema
    assert b.contexto_agenda is None
    assert len(almacen.activos()) == antes
