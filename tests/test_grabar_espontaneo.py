from benchmarks.grabar_espontaneo import TEMAS, normalizar


def test_normaliza_muletillas_y_autocorrecciones():
    assert normalizar("Eh... ponme, o sea, una alarma a las tres, no, ¡a las cuatro!") == \
        "ponme una alarma a las tres no a las cuatro"


def test_normaliza_tildes_y_espacios():
    assert normalizar("  ¿Qué   tiempo hará MAÑANA? ") == "que tiempo hara manana"


def test_temas_unicos_y_suficientes():
    assert len(TEMAS) >= 10 and len(set(TEMAS)) == len(TEMAS)
