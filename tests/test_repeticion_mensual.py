"""D18: repetición mensual; en meses sin ese día cae en el último día del mes (regla del usuario)."""
import datetime as dt

from core.recordatorios import interpretar, siguiente_ocurrencia
from tests.test_recuperacion import MundoD13

A = dt.datetime(2026, 12, 16, 10, 0)


def test_interpreta_el_cinco_de_cada_mes():
    r = interpretar("recuérdame pagar el arriendo el cinco de cada mes a las 8 de la mañana", A)
    assert r.texto == "pagar el arriendo" and r.repite == {"tipo": "mensual", "dia": 5}
    assert r.cuando == dt.datetime(2027, 1, 5, 8, 0)             # el 5 de diciembre ya pasó
    r2 = interpretar("recuérdame pagar la luz el 20 de cada mes", A)
    assert r2.cuando == dt.datetime(2026, 12, 20, 9, 0) and r2.repite["dia"] == 20
    assert interpretar("recuérdame pagar la luz todos los meses el 31", A).repite == {"tipo": "mensual", "dia": 31}
    assert interpretar("recuérdame cerrar caja el último día de cada mes", A).repite == {"tipo": "mensual", "dia": 31}


def test_dia_inexistente_cae_en_el_ultimo_dia_y_no_se_pierde_el_31():
    rep = {"tipo": "mensual", "dia": 31}
    ene = dt.datetime(2027, 1, 31, 9, 0)
    feb = siguiente_ocurrencia(ene, rep, ene)
    assert feb == dt.datetime(2027, 2, 28, 9, 0)                 # no bisiesto
    assert siguiente_ocurrencia(feb, rep, feb) == dt.datetime(2027, 3, 31, 9, 0)   # vuelve al 31
    ene28 = dt.datetime(2028, 1, 31, 9, 0)
    assert siguiente_ocurrencia(ene28, rep, ene28) == dt.datetime(2028, 2, 29, 9, 0)  # bisiesto
    assert siguiente_ocurrencia(dt.datetime(2028, 3, 31, 9), rep, dt.datetime(2028, 3, 31, 9)) == dt.datetime(2028, 4, 30, 9)


def test_cambio_de_anio_y_fecha_normal():
    rep = {"tipo": "mensual", "dia": 5}
    dic = dt.datetime(2026, 12, 5, 8, 0)
    assert siguiente_ocurrencia(dic, rep, dic) == dt.datetime(2027, 1, 5, 8, 0)


def test_suspension_larga_salta_a_la_primera_futura():
    rep = {"tipo": "mensual", "dia": 31}
    ene = dt.datetime(2027, 1, 31, 9, 0)
    assert siguiente_ocurrencia(ene, rep, dt.datetime(2027, 4, 2, 12, 0)) == dt.datetime(2027, 4, 30, 9, 0)


def test_en_el_vigilante_nace_una_sola_siguiente_y_no_se_duplica(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame pagar el arriendo el 31 de cada mes a las 8 de la mañana")
    (r,) = m.almacen.activos()
    assert r.cuando == "2026-12-31T08:00"
    m.ahora = dt.datetime(2026, 12, 31, 8, 5)
    for _ in range(3):
        v = m.vigilante()
        v.revisar()
        v.revisar()
    assert sorted(x.cuando for x in m.almacen.activos()) == ["2026-12-31T08:00", "2027-01-31T08:00"]
    m.ahora = dt.datetime(2027, 1, 31, 8, 5)
    m.vigilante().revisar()
    assert "2027-02-28T08:00" in [x.cuando for x in m.almacen.activos()]
