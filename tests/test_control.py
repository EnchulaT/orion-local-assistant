"""Atajos de teclado por socket (cara/control.py)."""
import threading

from cara.control import ServidorControl, enviar


def test_control_llama_al_manejador(tmp_path):
    llegó = threading.Event()
    servidor = ServidorControl({"ptt": llegó.set}, ruta=tmp_path / "control.sock").iniciar()
    try:
        enviar("ptt", ruta=tmp_path / "control.sock")
        assert llegó.wait(2)
    finally:
        servidor.cerrar()
    assert not (tmp_path / "control.sock").exists()
