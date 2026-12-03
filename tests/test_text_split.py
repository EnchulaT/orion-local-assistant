from core.text_split import dividir_para_tts as d


def test_oracion_gana():
    assert d("Hola, ¿cómo estás? Bien", True, 6) == (["Hola, ¿cómo estás?"], "Bien")


def test_corta_clausula_larga():
    assert d("Bueno, la capital de Francia es París, una ciudad", True, 6) == (["Bueno, la capital de Francia es París,"], "una ciudad")


def test_no_corta_si_no_es_primero():
    assert d("Bueno, la capital de Francia es París, una", False, 6) == ([], "Bueno, la capital de Francia es París, una")


def test_no_corta_decimales():
    assert d("Unos 3,5 millones de personas viven ahí, más o", True, 6) == (["Unos 3,5 millones de personas viven ahí,"], "más o")


def test_cero_desactiva():
    assert d("Bueno, la capital de Francia es París, una", True, 0)[0] == []
