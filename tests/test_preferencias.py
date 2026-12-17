import time
from datetime import datetime

import pytest

from core import preferencias as pf


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "p.db")


def test_j06_una_propuesta_no_es_una_preferencia_hasta_confirmarla(db):
    p = pf.proponer("musica", "salsa", "la pidió 3 veces", db)
    assert p["estado"] == "propuesta" and pf.vigentes(db) == {} and pf.pendientes(db) == [p]
    assert pf.confirmar(p["id"], db)["estado"] == "confirmada"
    assert pf.vigentes(db) == {"musica": "salsa"} and pf.pendientes(db) == []


def test_j06_rechazo_no_revive_la_misma_propuesta(db):
    p = pf.proponer("musica", "rock", ruta=db)
    pf.rechazar(p["id"], db)
    otra = pf.proponer("musica", "rock", ruta=db)
    assert otra["estado"] == "rechazada" and pf.vigentes(db) == {} and pf.pendientes(db) == []


def test_j06_contradiccion_queda_en_conflicto_y_no_pisa_la_confirmada(db):
    a = pf.proponer("volumen", "bajo", ruta=db)
    pf.confirmar(a["id"], db)
    b = pf.proponer("volumen", "alto", ruta=db)
    assert b["estado"] == "en_conflicto" and pf.vigentes(db) == {"volumen": "bajo"}
    assert pf.pendientes(db)[0]["valor"] == "alto"
    pf.confirmar(b["id"], db)                                          # el usuario decide: ahora manda «alto»
    assert pf.vigentes(db) == {"volumen": "alto"}


def test_j06_correccion_del_usuario_reemplaza_y_queda_confirmada(db):
    a = pf.proponer("ciudad", "Bogotá", ruta=db)
    pf.confirmar(a["id"], db)
    n = pf.corregir(a["id"], "Cali", db)
    assert n["estado"] == "confirmada" and pf.vigentes(db) == {"ciudad": "Cali"}
    with pytest.raises(KeyError):
        pf.confirmar(999, db)


def ts(dia, hora):
    return datetime(2026, 12, dia, hora, 30).timestamp()


def test_j06_rutina_se_propone_tras_varios_dias_en_la_misma_franja_y_no_antes(db):
    assert pf.observar("abrir spotify", ts(1, 8), db) is None
    assert pf.observar("abrir spotify", ts(1, 9), db) is None             # mismo día no suma
    assert pf.observar("abrir spotify", ts(2, 8), db) is None
    p = pf.observar("abrir spotify", ts(3, 7), db)
    assert p["clave"] == "rutina:abrir spotify" and p["valor"] == "mañana" and p["estado"] == "propuesta"
    assert pf.observar("abrir spotify", ts(4, 8), db) is None             # no repite la propuesta
    assert pf.vigentes(db) == {}                                          # una rutina observada no es una preferencia


def test_j06_franjas_distintas_no_se_mezclan(db):
    for dia, hora in ((1, 8), (2, 21), (3, 14)):
        assert pf.observar("ver series", ts(dia, hora), db) is None
