"""J19 en las rutas reales: lo que el agente atrapa queda registrado (depurado) y solo genera propuestas revisables."""
import types

from core import fallos
from tools.decorator import tool
import tools


def test_un_tool_roto_queda_registrado_sin_datos_personales():
    @tool(descripcion="roto de prueba")
    def roto_de_prueba():
        raise ValueError("no pude abrir /home/aln/secreto.txt para aln@correo.com con clave=abc123")

    for _ in range(3):
        tools.execute_tool("roto_de_prueba", {}, types.SimpleNamespace())
    props = fallos.propuestas(min_veces=3)
    assert len(props) == 1 and props[0].estado == "pendiente"
    texto = str(props[0])
    assert "aln" not in texto and "abc123" not in texto and "correo" not in texto.replace("<correo>", "")


def test_registro_apagado_o_roto_no_tumba_nada(monkeypatch):
    monkeypatch.setattr(fallos, "ACTIVO", False)
    assert fallos.registrar_seguro("x", ValueError("a")) is None
    monkeypatch.setattr(fallos, "ACTIVO", True)
    monkeypatch.setattr(fallos, "ARCHIVO", "/no/existe/fallos.db")
    assert fallos.registrar_seguro("x", ValueError("a")) is None      # no lanza


def test_una_propuesta_no_se_aplica_sola():
    for _ in range(3):
        fallos.registrar_seguro("router", ValueError("falló"))
    p = fallos.propuestas(min_veces=3)[0]
    assert p.estado == "pendiente"
    assert fallos.propuestas(min_veces=3)[0].estado == "pendiente"
