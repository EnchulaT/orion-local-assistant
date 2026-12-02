from types import SimpleNamespace
from core.latency import TurnLatency, marcar


def reloj(valores):
    it = iter(valores)
    return lambda: next(it)


def test_deltas_relativos_a_fin_habla():
    lat = TurnLatency(clock=reloj([10.0, 10.3, 10.9]))
    lat.mark("fin_habla")
    lat.mark("fin_turno")
    lat.mark("tts_primer_audio")
    assert lat.deltas_ms() == {"fin_habla": 0, "fin_turno": 300, "tts_primer_audio": 900}


def test_primera_marca_gana_y_t_explicito():
    lat = TurnLatency(clock=reloj([5.0, 6.0]))
    lat.mark("fin_habla", t=4.5)
    lat.mark("fin_turno")
    lat.mark("fin_turno")
    assert lat.deltas_ms() == {"fin_habla": 0, "fin_turno": 500}


def test_linea_log_incluye_ruta():
    lat = TurnLatency(clock=reloj([1.0, 1.25]))
    lat.set_ruta("atajo")
    lat.mark("fin_habla")
    lat.mark("fin_turno")
    assert lat.linea_log() == '[LAT] {"fin_habla": 0, "fin_turno": 250, "ruta": "atajo"}'


def test_marcar_sin_turno_no_falla():
    marcar(SimpleNamespace(), "fin_habla")
