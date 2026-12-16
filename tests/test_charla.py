"""Modo charla: activar/terminar, inactividad, filtro de lo que se oye y prioridad de escucha."""
import wave

import numpy as np
import pytest

import tools
from audio.hablante import FiltroCharla
from core.charla import ModoCharla
from core.turnos import elegir_disparador

CONFIG = {"generic_tools_enabled": True}


def test_se_apaga_por_inactividad():
    t = [0.0]
    c = ModoCharla(inactividad_s=120, reloj=lambda: t[0])
    c.activar()
    t[0] = 100
    c.turno_aceptado()
    t[0] = 200
    assert not c.vencida()
    t[0] = 221
    assert c.vencida()


def test_prioridad():
    assert elegir_disparador(False, False, 0, False, pregunta_pendiente=False, charla=True) == "CHARLA"
    assert elegir_disparador(False, False, 0, False, pregunta_pendiente=True, charla=True) == "PREGUNTA"
    assert elegir_disparador(True, False, 0, False, pregunta_pendiente=True, charla=True) == "CONFIRM"
    assert elegir_disparador(False, True, 0, False, charla=True) == "BARGE"


def _wav(ruta, amplitud):
    t = np.arange(16000 * 2) / 16000
    datos = (amplitud * np.sin(2 * np.pi * 200 * t) * 32767).astype(np.int16)
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(datos.tobytes())
    return ruta


class _Voz:
    def __init__(self, parecido):
        self.p = parecido

    def parecido(self, muestras, sr):
        return self.p


@pytest.mark.parametrize("amplitud, voz, texto, acepta", [
    (0.2, 0.9, "oye y qué opinas de los gatos", True),
    (0.2, 0.9, "sí", False),                       # muy corto
    (0.01, 0.9, "oye y qué opinas de los gatos", False),   # lejos del micrófono (la tele)
    (0.2, 0.3, "oye y qué opinas de los gatos", False),    # otra voz
    (0.2, None, "oye y qué opinas de los gatos", True),    # sin perfil: solo nivel y texto
])
def test_filtro(tmp_path, amplitud, voz, texto, acepta):
    f = FiltroCharla({"charla_voz_min": 0.65}, _Voz(voz))
    assert f.aceptar(_wav(tmp_path / "t.wav", amplitud), texto)[0] is acepta


@pytest.mark.parametrize("texto", ["hola", "Y ni siquiera estoy hablando mal, no, no estoy pronunciando "
                                   "bien, me parece que estoy pronunciando bien, sí ok"])
def test_filtro_por_defecto_no_mira_la_voz(tmp_path, texto):
    """Con la config por defecto (logs 2026-12-11) el parecido de voz ya no rechaza a la usuaria,
    acepta respuestas de una palabra y frases con palabras repetidas; habla baja (nivel 0,03) pasa."""
    from core.config import DEFAULT_CONFIG
    f = FiltroCharla(DEFAULT_CONFIG, _Voz(0.3))
    assert f.aceptar(_wav(tmp_path / "t.wav", 0.045), texto)[0] is True     # RMS ≈ 0,032


@pytest.mark.parametrize("texto, tool", [
    ("BMO, hablemos", "activar_charla"), ("charlemos un rato", "activar_charla"),
    ("chao BMO", "terminar_charla"), ("ya no", "terminar_charla"),
    ("Dejemos de hablar", "terminar_charla"), ("BMO, deja de hablar", "terminar_charla"),
])
def test_atajos(texto, tool):
    assert tools.match_shortcut(texto, CONFIG)[0] == tool


@pytest.mark.parametrize("texto", ["ya no quiero pizza", "¿cómo hablemos de política?", "chao pescao es un dicho"])
def test_no_son_atajos(texto):
    m = tools.match_shortcut(texto, CONFIG)
    assert m is None or m[0] not in ("activar_charla", "terminar_charla")
