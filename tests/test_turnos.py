from core.turnos import elegir_disparador, preroll_para, texto_para_memoria, BargeInDecider


def test_confirmacion_tiene_prioridad():
    assert elegir_disparador(True, True, 6, True) == "CONFIRM"


def test_barge_in_antes_que_follow():
    assert elegir_disparador(False, True, 6, True) == "BARGE"


def test_follow_solo_si_hubo_respuesta():
    assert elegir_disparador(False, False, 6, True) == "FOLLOW"
    assert elegir_disparador(False, False, 6, False) is None
    assert elegir_disparador(False, False, 0, True) is None


def test_memoria_interrumpida():
    # Sin marca «[interrumpido]»: el modelo la copiaba como respuesta (log real del 2026-12-02).
    assert texto_para_memoria("A. B. C.", ["A.", "B."], True) == "A. B."
    assert texto_para_memoria("A. B.", [], True) == ""
    assert texto_para_memoria("A. B.", ["A."], False) == "A. B."


def test_decider_baja_y_confirma():
    d = BargeInDecider(duck_frames=5, confirm_frames=11, restore_frames=25)
    salidas = [d.feed(True) for _ in range(11)]
    assert salidas[4] == "bajar" and salidas[10] == "confirmar" and salidas.count("nada") == 9


def test_decider_restaura_si_no_confirma():
    d = BargeInDecider(duck_frames=5, confirm_frames=11, restore_frames=25)
    salidas = [d.feed(True) for _ in range(5)] + [d.feed(False) for _ in range(30)]
    assert "restaurar" in salidas and "confirmar" not in salidas


def test_preroll_solo_para_barge_in_por_voz():
    assert preroll_para("BARGE", "voz", 350) == 0.85
    # Tras «bmo» el audio previo es el wake word: incluirlo cerraba el turno al instante.
    assert preroll_para("WAKE", None, 350) == 0.0
    assert preroll_para("BARGE", "wakeword", 350) == 0.0
    assert preroll_para("CONFIRM", None, 350) == 0.0
    assert preroll_para("FOLLOW", None, 350) == 0.0


def test_frase_puente_no_repite_la_ultima():
    from audio.frases_cache import FRASES_PUENTE
    from core.turnos import elegir_frase_puente
    assert all(elegir_frase_puente(FRASES_PUENTE, "A ver…") != "A ver…" for _ in range(50))
    assert elegir_frase_puente(["Solo esta."], "Solo esta.") == "Solo esta."


# --- Compuertas de nivel (activaciones y turnos casi en silencio, log 2026-12-03 08:27) ---
import numpy as np

from core.turnos import pico


def test_pico_ignora_desfase_de_continua():
    m = np.full(1000, 0.3, np.float32)
    m[500] = 0.32
    assert abs(pico(m) - 0.02) < 1e-3


def test_pico_de_vacio_es_cero():
    assert pico(np.zeros(0, np.float32)) == 0.0


# --- Avisos (timer) que llegan en medio de un turno (log 2026-12-03 12:40) ---
from core.turnos import BuzonAvisos


def test_aviso_fuera_de_turno_se_dice_ya():
    dichos = []
    b = BuzonAvisos(dichos.append)
    b.avisar("¡Se acabó el timer!")
    assert dichos == ["¡Se acabó el timer!"]


def test_aviso_en_turno_espera_al_final():
    dichos = []
    b = BuzonAvisos(dichos.append)
    b.empezar_turno()
    b.avisar("uno")
    b.avisar("dos")
    assert dichos == []
    assert b.terminar_turno() == 2
    assert dichos == ["uno", "dos"]
    assert b.terminar_turno() == 0
    b.avisar("tres")
    assert dichos == ["uno", "dos", "tres"]


# --- Confirmaciones con el texto de Nemotron  ---
from core.turnos import respuesta_confirmacion


def test_confirmacion_clara():
    assert respuesta_confirmacion("No, no, no quiero que apagues el computador") == "no"
    assert respuesta_confirmacion("Sí, apágalo") == "si"
    assert respuesta_confirmacion("dale") == "si"
    assert respuesta_confirmacion("Cancela") == "no"
    assert respuesta_confirmacion("mejor no") == "no"


def test_confirmacion_dudosa():
    assert respuesta_confirmacion("") is None
    assert respuesta_confirmacion("sí, no sé") is None           # mezcla
    assert respuesta_confirmacion("sinceramente prefiero esperar") is None
    assert respuesta_confirmacion("C.") is None


class RelojFalso:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def test_confirmacion_si_no_y_vencida():
    from core.turnos import Confirmacion
    reloj = RelojFalso()
    c = Confirmacion(ventana_s=18, reloj=reloj)
    assert not c.pendiente() and not c.vencida()
    c.pedir("system_shutdown")
    reloj.t += 10
    assert c.pendiente() and c.segundos_restantes() == 8
    assert c.resolver("Sí, dale") == ("si", "system_shutdown")
    assert c.accion is None and not c.pendiente()
    c.pedir("system_reboot")
    assert c.resolver("no, cancela") == ("no", "system_reboot")
    c.pedir("system_suspend")
    reloj.t += 19
    assert c.vencida() and not c.pendiente()
    assert c.resolver("sí") == ("vencida", "system_suspend")


def test_confirmacion_ambigua_o_rara_cancela():
    from core.turnos import Confirmacion
    c = Confirmacion(reloj=RelojFalso())
    for texto in ("sí... no, espera", "¿qué hora es?", ""):
        c.pedir("system_shutdown")
        assert c.resolver(texto)[0] == "no", texto
    c.pedir("system_shutdown")
    assert c.resolver("yeah")[0] == "si"


import pytest as _pytest

from core.turnos import frase_incompleta


@_pytest.mark.parametrize("texto, a_medias", [
    ("Por favor, recuérdame que el viernes de dos a cuatro de la tarde", True),
    ("45x", True), ("45x12", False),
    ("recuérdame", True), ("abre", True), ("busca quién es el", True), ("Abre YouTube en el", True),
    ("¿qué hora es?", False), ("Prende el televisor", False), ("Recuérdame que tengo pendiente", False),
    ("Recuérdame que el viernes a las nueve de la mañana tengo una reunión", False), ("", False),
])
def test_frase_incompleta(texto, a_medias):
    assert frase_incompleta(texto) is a_medias


# --- parece_orden: órdenes que caen en la charla sin tool ---

import pytest as _pytest

from core.turnos import parece_orden


@_pytest.mark.parametrize("frase", [
    "abre spotify y pon algo", "Pon música", "BMO, por favor apaga las luces", "¿Podrías cerrar eso?",
    "Sierra la cosa esa", "mándale un mensaje a mi mamá", "sube el volumen", "Oye, ¿me puedes prender el ventilador?",
])
def test_parece_orden(frase):
    assert parece_orden(frase)


@_pytest.mark.parametrize("frase", [
    "¿qué opinas de los gatos?", "cuéntame algo", "dime una cosa bonita", "me gusta poner música",
    "¿por qué el cielo es azul?", "hola", "", "mira, hoy estuve cansada", "la pon-pon",
])
def test_no_parece_orden(frase):
    assert not parece_orden(frase)


def test_infinitivo_solo_tras_pedido():
    assert not parece_orden("poner música me relaja")
    assert parece_orden("¿puedes poner música?")
