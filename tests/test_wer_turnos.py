from benchmarks.wer_turnos import sustituciones


def test_sustitucion_simple():
    assert sustituciones("abre youtube", "abro youtube") == [("abro", "abre")]


def test_sin_diferencias_no_hay_sustituciones():
    assert sustituciones("hola bmo", "Hola, BMO") == []


def test_borrado_e_insercion_no_son_sustituciones():
    assert sustituciones("pon la tele", "pon tele") == []
    assert sustituciones("pon tele", "pon la tele") == []


def test_varias_sustituciones_en_orden():
    assert sustituciones("abre la univalle", "abro la univaye") == [("abro", "abre"), ("univaye", "univalle")]
