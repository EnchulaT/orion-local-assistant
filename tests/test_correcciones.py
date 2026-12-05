from core.correcciones import corregir


def test_palabra_con_mayusculas():
    assert corregir("hola bimo", {"bimo": "BMO"}) == "hola BMO"
    assert corregir("Bimo, abre", {"bimo": "BMO"}) == "BMO, abre"


def test_no_toca_dentro_de_otra_palabra():
    assert corregir("bimotor", {"bimo": "BMO"}) == "bimotor"


def test_frase_completa():
    assert corregir("pon you tube", {"you tube": "YouTube"}) == "pon YouTube"


def test_ignora_tildes_al_buscar():
    assert corregir("Univayé", {"univaye": "Univalle"}) == "Univalle"


def test_tabla_vacia_deja_el_texto():
    assert corregir("hola bimo", {}) == "hola bimo"
    assert corregir("hola bimo", None) == "hola bimo"


def test_frase_larga_gana_a_palabra_suelta():
    tabla = {"abro": "abre", "abro youtube": "abre YouTube"}
    assert corregir("abro youtube", tabla) == "abre YouTube"
