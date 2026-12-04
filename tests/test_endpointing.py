import numpy as np
from audio.endpointing import (EnergyEndpointer, VadTurnEndpointer, cargar_endpointer_vad,
                              FIN, SIN_VOZ, HABLANDO)
CFG = {"silence_threshold": 0.01, "silence_duration": 0.32, "noise_calibration_seconds": 0.064}
def f(v): return np.full(512, v, np.float32)

def test_voz_y_silencio_cierra_turno():
    e = EnergyEndpointer(CFG, no_speech_timeout=1.0)
    estados = [e.feed(f(0.0)) for _ in range(2)] + [e.feed(f(0.2)) for _ in range(5)] + [e.feed(f(0.0)) for _ in range(10)]
    assert FIN in estados and e.primer_voz == 2 and e.ultima_voz == 6
    assert estados.index(FIN) == 6 + 10        # 10 frames de silencio = 320 ms

def test_sin_voz_por_timeout():
    e = EnergyEndpointer(CFG, no_speech_timeout=1.0)
    estados = [e.feed(f(0.0)) for _ in range(40)]
    assert SIN_VOZ in estados and e.primer_voz is None   # 2 de calibración + 32 sin voz (1,0 s)


class VadFalso:
    def __init__(self, patron):
        self.p = iter(patron)

    def is_speech(self, frame):
        return next(self.p)


class TurnoFalso:
    def __init__(self, prob):
        self.prob = prob
        self.llamadas = 0

    def prob_completo(self, audio):
        self.llamadas += 1
        return self.prob


def correr(patron, prob, **kw):
    turno = TurnoFalso(prob)
    e = VadTurnEndpointer(VadFalso(patron), turno, **kw)
    estados = [e.feed(np.zeros(512, np.float32)) for _ in patron]
    return e, turno, estados


def test_turno_completo_corta_a_250ms():
    e, t, est = correr([False] * 3 + [True] * 10 + [False] * 20, 0.9)
    assert est.index(FIN) == 3 + 10 + 8 - 1 and t.llamadas == 1 and e.primer_voz == 3 and e.ultima_voz == 12


def test_turno_incompleto_espera_hasta_max_silencio():
    e, t, est = correr([True] * 10 + [False] * 45, 0.1)
    assert est.index(FIN) == 10 + 38 - 1 and t.llamadas == 1


def test_pausa_y_nueva_voz_reconsulta():
    _, t, est = correr([True] * 5 + [False] * 10 + [True] * 5 + [False] * 10, 0.1)
    assert t.llamadas == 2 and FIN not in est


def test_ruido_corto_no_es_voz():
    _, t, est = correr([True, True] + [False] * 200, 0.9, no_speech_timeout=1.0)
    assert SIN_VOZ in est and t.llamadas == 0


def test_sin_modelos_devuelve_none(tmp_path):
    assert cargar_endpointer_vad({"vad_model": str(tmp_path / "no.onnx")}, 4.5) is None


def correr_con_texto(patron, prob, texto):
    turno = TurnoFalso(prob)
    e = VadTurnEndpointer(VadFalso(patron), turno, max_silence_incompleta_ms=2500)
    e.texto_parcial = lambda: texto
    return [e.feed(np.zeros(512, np.float32)) for _ in patron]


def test_frase_a_medias_no_corta_en_la_pausa():
    # Smart Turn dice «completo», pero el texto termina en «de la»: se espera hasta 2,5 s.
    est = correr_con_texto([True] * 10 + [False] * 90, 0.9, "recuérdame que el viernes de la")
    assert est.index(FIN) == 10 + 79 - 1


def test_frase_completa_corta_igual_que_antes():
    est = correr_con_texto([True] * 10 + [False] * 20, 0.9, "prende el televisor")
    assert est.index(FIN) == 10 + 8 - 1


def test_texto_parcial_que_falla_no_rompe():
    turno = TurnoFalso(0.9)
    e = VadTurnEndpointer(VadFalso([True] * 10 + [False] * 20), turno)
    e.texto_parcial = lambda: 1 / 0
    est = [e.feed(np.zeros(512, np.float32)) for _ in range(30)]
    assert est.index(FIN) == 10 + 8 - 1
