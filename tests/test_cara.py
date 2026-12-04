"""Cara de BMO: traducción de estados a órdenes y canal de control (sin ventana)."""
import threading

from cara.cliente import CaraBMO, TraductorCara, forma_de_hablar
from cara.control import ServidorControl, enviar
from core.state import BotStates


def test_forma_de_hablar():
    assert forma_de_hablar("Son las tres.") == "charla"
    assert forma_de_hablar("¡Claro que sí!") == "alegre"
    assert forma_de_hablar("jaja, qué chiste") == "alegre"
    assert forma_de_hablar("x" * 200) == "explicando"
    assert forma_de_hablar("") == "charla"


def test_turno_completo():
    t = TraductorCara()
    assert t.cambiar_estado(BotStates.LISTENING) == {"grande": True, "expresion": "escuchando"}
    assert t.cambiar_estado(BotStates.THINKING) == {"grande": True, "expresion": "pensando"}
    assert t.cambiar_estado(BotStates.SPEAKING) == {"grande": True, "hablar": "charla"}
    assert t.texto_respuesta("Son las tres") is None
    assert t.texto_respuesta(" de la tarde, ¡qué bien!") == {"hablar": "alegre"}
    assert t.texto_respuesta(" sí") is None
    assert t.cambiar_estado(BotStates.SPEAKING) is None  # sigue hablando igual
    assert t.cambiar_estado(BotStates.IDLE) == {"grande": False, "reposo": True}


def test_turno_nuevo_olvida_el_texto_anterior():
    t = TraductorCara()
    t.cambiar_estado(BotStates.SPEAKING)
    t.texto_respuesta("¡Hola!")
    t.cambiar_estado(BotStates.LISTENING)
    assert t.cambiar_estado(BotStates.SPEAKING) == {"grande": True, "hablar": "charla"}


def test_texto_fuera_de_turno_no_manda_nada():
    t = TraductorCara()
    t.cambiar_estado(BotStates.THINKING)
    assert t.texto_respuesta("¡algo!") is None


def test_estado_desconocido_no_manda_nada():
    assert TraductorCara().cambiar_estado("otro") is None


def test_cara_sin_ventana_no_falla():
    cara = CaraBMO(python="/no/existe/python3")
    assert cara.iniciar(espera_s=0) is False
    cara.estado(BotStates.LISTENING)
    cara.timer(60)
    cara.cerrar()


def test_cara_con_ventana_falsa_recibe_lineas_json(tmp_path):
    salida = tmp_path / "recibido.txt"
    falsa = tmp_path / "falsa.py"
    falsa.write_text(f"import sys\nopen({str(salida)!r}, 'w').write(sys.stdin.read())\n")
    import sys
    cara = CaraBMO(python=sys.executable, ventana=falsa)
    assert cara.iniciar(espera_s=0.2)
    cara.estado(BotStates.LISTENING)
    cara.buscar("clima en cali")
    cara.cerrar()
    lineas = salida.read_text().splitlines()
    assert lineas == ['{"grande": true, "expresion": "escuchando"}', '{"buscar": "clima en cali"}']


def test_control_llama_al_manejador(tmp_path):
    llegó = threading.Event()
    servidor = ServidorControl({"ptt": llegó.set}, ruta=tmp_path / "control.sock").iniciar()
    try:
        enviar("ptt", ruta=tmp_path / "control.sock")
        assert llegó.wait(2)
    finally:
        servidor.cerrar()
    assert not (tmp_path / "control.sock").exists()
