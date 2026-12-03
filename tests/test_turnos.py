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
