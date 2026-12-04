"""Chistes curados: atajos y sin repetir."""
import random

import tools
import tools.chistes as ch

CONFIG = {"generic_tools_enabled": True, "busqueda_atajo": True}


def test_atajos():
    for texto in ["BMO, cuéntame un chiste", "dime otro chiste", "hazme reír", "¿sabes algún chiste?"]:
        assert tools.match_shortcut(texto, CONFIG)[0] == "contar_chiste"


def test_no_repite_hasta_agotar():
    ch._pendientes.clear()
    rng = random.Random(1)
    vistos = [ch.siguiente_chiste(rng) for _ in ch.CHISTES]
    assert sorted(vistos) == sorted(ch.CHISTES)


def test_todos_tienen_remate():
    assert all(" — " in c and c.startswith("¿") for c in ch.CHISTES)
