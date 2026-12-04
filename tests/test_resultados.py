from tools.resultados import interpretar


def test_codigos_y_prefijos():
    assert interpretar(None) == ("nada", None)
    assert interpretar("") == ("nada", None)
    assert interpretar("IMAGE_CAPTURE_TRIGGERED") == ("camara", None)
    assert interpretar("CONFIRM_ACTION::system_shutdown") == ("confirmar", "system_shutdown")
    assert interpretar("SEARCH_EMPTY") == ("decir", "Busqué, pero no encontré nada sobre eso.")
    assert interpretar("CALC_ERROR::division by zero") == ("decir", "No pude calcular eso, perdón.")
    assert interpretar("SAY::Hola :: chao") == ("decir", "Hola :: chao")
    assert interpretar("TIMER_RESULT::Listo, 5 minutos.") == ("decir", "Listo, 5 minutos.")
    assert interpretar("TIMER_ERROR::No entendí el tiempo.") == ("decir", "No entendí el tiempo.")


def test_lo_demas_se_resume():
    assert interpretar("DEEP RESEARCH RESULTS\nfuente 1...").tipo == "resumir_profundo"
    assert interpretar("Resultado 1: el clima en Cali...") == ("resumir", "Resultado 1: el clima en Cali...")
    assert interpretar("SEARCH_EMPTYISH texto").tipo == "resumir"     # no confunde prefijos parecidos


def test_mensajes_resumen():
    from llm.prompts import mensajes_resumen
    m = mensajes_resumen("notas", "¿qué?", profundo=True)
    assert "deep research" in m[0]["content"] and m[1]["content"].startswith("Research notes:\nnotas")
    assert mensajes_resumen("n", "p")[1]["content"] == "Web search notes:\nn\n\nQuestion: p"


def test_pantalla():
    from tools.resultados import interpretar
    assert interpretar("SCREEN_CAPTURE_TRIGGERED").tipo == "pantalla"


def test_silencio_no_dice_nada():
    assert interpretar("SILENCIO") == ("nada", None)
