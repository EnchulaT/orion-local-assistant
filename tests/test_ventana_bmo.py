"""«BMO, desaparece / aparece»: solo como orden completa."""
import pytest

import tools
import tools.ventana_bmo as v

CONFIG = {"generic_tools_enabled": True}


@pytest.mark.parametrize("texto, tool", [
    ("BMO, desaparece", "esconder_cara"), ("Escóndete, por favor.", "esconder_cara"),
    ("quítate de la pantalla", "esconder_cara"), ("Vimo, muéstrate", "mostrar_cara"),
    ("Aparece.", "mostrar_cara"), ("déjate ver", "mostrar_cara"),
])
def test_ordenes(texto, tool):
    assert tools.match_shortcut(texto, CONFIG)[0] == tool


@pytest.mark.parametrize("texto", ["¿cómo desaparece un agujero negro?", "aparece la tele",
                                   "cuando aparece el cometa"])
def test_no_son_ordenes(texto):
    m = tools.match_shortcut(texto, CONFIG)
    assert m is None or m[0] not in ("esconder_cara", "mostrar_cara")


def test_esconder_y_mostrar():
    llamadas = []

    class Ctx:
        cara_escondida = False

        class vista:
            esconder = staticmethod(llamadas.append)
    ctx = Ctx()
    v.esconder_cara(context=ctx)
    assert ctx.cara_escondida and llamadas == []      # se esconde al terminar el turno (agent.py)
    v.mostrar_cara(context=ctx)
    assert not ctx.cara_escondida and llamadas == [False]


def test_desaparece_no_responde():
    import types

    from tools.decorator import _wrap_result
    assert _wrap_result("SILENCIO") == "SILENCIO"
    ctx = types.SimpleNamespace(cara_escondida=False, vista=types.SimpleNamespace(esconder=lambda b: None))
    assert tools.execute_tool("esconder_cara", {}, ctx) == "SILENCIO"
    assert ctx.cara_escondida is True
