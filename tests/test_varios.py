"""Varias órdenes en una frase (tools.match_varios)."""
import pytest

import tools
import tools.mis_tools.control_tv  # noqa: F401 (registra los tools de la tele)
import tools.ventana_bmo  # noqa: F401

CONFIG = {"generic_tools_enabled": True, "busqueda_atajo": True, "deep_research_enabled": True}


def _nombres(texto):
    r = tools.match_varios(texto, CONFIG)
    return [n for n, _ in r] if r else None


@pytest.mark.parametrize("texto, esperado", [
    ("Prende la tele y abre YouTube", ["tv_encender", "tv_abrir_app"]),
    ("prende la tele y luego pon netflix", ["tv_encender", "tv_abrir_app"]),
    ("pon el volumen de la tele en 10, después escóndete", ["tv_fijar_volumen", "esconder_cara"]),
    ("¿qué hora es y cuánta batería me queda?", ["get_time", "battery_status"]),
    ("abre youtube y prende la tele", ["open_youtube", "tv_encender"]),
])
def test_varias_ordenes(texto, esperado):
    assert _nombres(texto) == esperado


@pytest.mark.parametrize("texto", ["busca perros y gatos", "noticias de Cali y del Valle",
                                   "prende la tele", "cuéntame algo y ya"])
def test_una_sola_o_ninguna(texto):
    assert _nombres(texto) is None
