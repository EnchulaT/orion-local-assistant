import time
import types

from core.turnos import BuzonAvisos
from tools.system_tools import handle_set_timer


def test_timer_espera_a_que_termine_el_turno():
    dichos = []
    ctx = types.SimpleNamespace(avisos=BuzonAvisos(dichos.append))
    ctx.avisos.empezar_turno()
    assert handle_set_timer({"seconds": 1, "label": "pasta"}, context=ctx).startswith("TIMER_RESULT::")
    time.sleep(1.3)
    assert dichos == []                       # BMO estaba grabando/respondiendo: no habla encima
    ctx.avisos.terminar_turno()
    assert dichos == ["¡Se acabó el timer de pasta!"]
