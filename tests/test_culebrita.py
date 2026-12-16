"""La vista de la culebrita traduce estados y no tumba al agente si la ventana no existe."""
import json
import sys

from core.state import BotStates
from ui.vista_culebrita import VistaCulebrita, estado_culebrita


def test_traduce_estados():
    assert estado_culebrita(BotStates.LISTENING) == "escuchando"
    assert estado_culebrita(BotStates.SPEAKING) == "hablando"
    assert estado_culebrita(BotStates.ERROR) == "enojado"
    assert estado_culebrita("otro") is None


def test_manda_cada_estado_una_vez_y_respeta_la_busqueda():
    v = VistaCulebrita()
    enviadas = []
    v.enviar = enviadas.append
    v.estado(BotStates.LISTENING)
    v.estado(BotStates.LISTENING)
    v.estado(BotStates.THINKING)
    v.buscar("clima")
    v.estado(BotStates.THINKING)          # sigue buscando
    v.fin_busqueda()
    v.estado(BotStates.SPEAKING)
    assert [o["estado"] for o in enviadas] == ["escuchando", "pensando", "buscando", "hablando"]


def test_sin_ventana_no_revienta(tmp_path):
    v = VistaCulebrita(python="/no/existe/python")
    assert v.iniciar(espera_s=0) is False
    v.estado(BotStates.IDLE)
    v.cerrar()


def test_proceso_recibe_json_por_stdin(tmp_path):
    """Con un «ventana» falsa que guarda lo que recibe: llega una línea JSON por estado."""
    salida = tmp_path / "recibido.txt"
    falsa = tmp_path / "ventana.py"
    falsa.write_text(f"import sys\nopen({str(salida)!r}, 'w').write(sys.stdin.read())\n")
    v = VistaCulebrita(python=sys.executable, ventana=falsa)
    assert v.iniciar(espera_s=0.2)
    v.estado(BotStates.THINKING)
    v.cerrar()
    v.proc.wait(5)
    assert [json.loads(x) for x in salida.read_text().splitlines()] == [{"estado": "pensando"}]


def test_animo_dura_el_turno_y_respeta_la_busqueda():
    v = VistaCulebrita()
    enviadas = []
    v.enviar = enviadas.append
    v.estado(BotStates.LISTENING)
    v.texto_usuario("eres una idiota")
    v.estado(BotStates.THINKING)
    v.estado(BotStates.SPEAKING)
    v.estado(BotStates.IDLE)
    v.estado(BotStates.LISTENING)
    v.texto_usuario("gracias")
    v.buscar("clima")                     # buscando gana al ánimo mientras busca
    v.fin_busqueda()
    v.estado(BotStates.SPEAKING)
    v.estado(BotStates.IDLE)
    v.texto_usuario("pon música")
    v.estado(BotStates.SPEAKING)
    assert [o["estado"] for o in enviadas] == ["escuchando", "enojado", "reposo", "escuchando", "carino",
                                               "buscando", "carino", "reposo", "hablando"]
