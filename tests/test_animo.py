import pytest

from core.animo import animo_de


@pytest.mark.parametrize("texto", ["eres una idiota", "Cállate ya", "hijueputa, qué calor", "gracias, estúpida",
                                   "no sirves para nada", "malparido aparato"])
def test_groserias_la_enojan(texto):
    assert animo_de(texto) == "enojado"


@pytest.mark.parametrize("texto", ["gracias", "¡Qué linda!", "eres la mejor", "te quiero mucho", "Muy bien",
                                   "bien hecho", "estás muy bonita hoy"])
def test_cumplidos_la_ponen_carinosa(texto):
    assert animo_de(texto) == "carino"


@pytest.mark.parametrize("texto", ["pon música", "qué bonito día hace", "estoy muy bien", "peso bruto",
                                   "lo que mejor funciona", "marica, qué calor", "", None])
def test_lo_demas_no_cambia_el_animo(texto):
    assert animo_de(texto) is None
