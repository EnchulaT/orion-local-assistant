import threading

from core.state import BotStates
from llm.stream_hablado import PEDIR_REPETIR, consumir_stream

TOOLS = [{"type": "function", "function": {"name": "que_sabes_de_mi", "parameters": {"properties": {}}}}]


class Vista:
    def __init__(self):
        self.eventos = []

    def inicio_respuesta(self):
        self.eventos.append("inicio")

    def respuesta(self, t):
        self.eventos.append(t)

    def fin_respuesta(self):
        self.eventos.append("fin")


class Ctx:
    def __init__(self):
        self.vista = Vista()
        self.tts_queue, self.tts_queue_lock = [], threading.Lock()
        self.interrupted, self.thinking_sound_active = threading.Event(), threading.Event()
        self.turn_latency = None
        self.estados, self.dicho = [], []

    def set_state(self, estado, msg="", cam_path=None):
        self.estados.append(estado)

    def _say(self, texto, log_as_assistant=True):
        self.dicho.append(texto)


def trozos(*textos):
    return [{"message": {"content": t}} for t in textos]


def test_habla_por_frases_mientras_llega():
    ctx = Ctx()
    calls, texto = consumir_stream(ctx, trozos("Hola, soy ", "BMO. ¿Quieres ", "jugar?"), primeras_palabras=0)
    assert calls is None and texto == "Hola, soy BMO. ¿Quieres jugar?"
    assert ctx.tts_queue == ["Hola, soy BMO.", "¿Quieres jugar?"]
    assert ctx.estados == [BotStates.SPEAKING] and ctx.vista.eventos[0] == "inicio" and ctx.vista.eventos[-1] == "fin"


def test_tool_calls_no_hablan():
    ctx = Ctx()
    stream = [{"message": {"tool_calls": [{"function": {"name": "get_time", "arguments": {}}}]}}]
    calls, texto = consumir_stream(ctx, stream, tools_arg=TOOLS)
    assert calls[0]["function"]["name"] == "get_time" and texto is None and ctx.tts_queue == []


def test_llamada_escrita_como_texto():
    ctx = Ctx()
    calls, _ = consumir_stream(ctx, trozos("que_sabes_de_mi{}"), tools_arg=TOOLS)
    assert calls == [{"function": {"name": "que_sabes_de_mi", "arguments": {}}}]
    ctx = Ctx()   # sin tools (tras la guarda): pide repetir en vez de leer el nombre del tool
    calls, texto = consumir_stream(ctx, trozos("que_sabes_de_mi{}"), tools_conocidas=TOOLS)
    assert calls is None and texto == PEDIR_REPETIR and ctx.tts_queue == [PEDIR_REPETIR]


def test_corte_por_num_predict_no_dice_el_pedazo_suelto():
    # 2026-12-06: la respuesta del 3D llegó al techo de tokens y BMO terminó diciendo «3».
    ctx = Ctx()
    stream = trozos("Primero se proyectan dos imágenes. ", "Cada ojo ve una. 3") + [
        {"message": {"content": ""}, "done": True, "done_reason": "length"}]
    calls, texto = consumir_stream(ctx, stream, primeras_palabras=0)
    assert ctx.tts_queue == ["Primero se proyectan dos imágenes.", "Cada ojo ve una."]
    assert calls is None and texto == "Primero se proyectan dos imágenes. Cada ojo ve una."
    assert ctx.vista.eventos[-1] == "fin"


def test_fin_normal_si_dice_el_ultimo_pedazo():
    ctx = Ctx()
    stream = trozos("Hola. Listo") + [{"message": {"content": ""}, "done": True, "done_reason": "stop"}]
    consumir_stream(ctx, stream, primeras_palabras=0)
    assert ctx.tts_queue == ["Hola.", "Listo"]


def test_sin_texto_dice_puntos_y_si_se_interrumpe_calla():
    ctx = Ctx()
    assert consumir_stream(ctx, []) == (None, "...") and ctx.dicho == ["..."]
    ctx = Ctx()
    ctx.interrupted.set()
    assert consumir_stream(ctx, trozos("Hola.")) == (None, "") and ctx.dicho == [] and ctx.tts_queue == []


def test_filtro_no_dice_la_oferta_generica_ni_la_guarda():
    from core.estilo import FiltroFrases
    ctx = Ctx()
    calls, texto = consumir_stream(ctx, trozos("Qué rico, la salsa es lo ", "máximo. ¿Hay algo más ",
                                               "en lo que te ayude?"), primeras_palabras=0, filtro=FiltroFrases(1))
    assert ctx.tts_queue == ["Qué rico, la salsa es lo máximo."]
    assert texto == "Qué rico, la salsa es lo máximo."
