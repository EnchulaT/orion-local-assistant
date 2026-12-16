"""D22: resumen inicial configurable (desactivado, primer arranque, segundo arranque con acumulados)."""
import datetime as dt

from tests.test_recuperacion import MundoD13


def _v(m, **kw):
    v = m.vigilante()
    v.resumen_del_dia = kw.get("diario", True)
    v.al_arrancar = kw.get("arranque", False)
    return v


def _agenda(m):
    m.crear("recuérdame llamar a Juan hoy a las 5 de la tarde")
    m.crear("agrega pagar el internet a mis pendientes")


def test_desactivado_no_dice_nada(tmp_path):
    m = MundoD13(tmp_path)
    _agenda(m)
    v = _v(m, diario=False, arranque=False)
    v.revisar()
    assert m.dichos == []


def test_primer_arranque_dice_agenda_y_pendientes_una_sola_vez_al_dia(tmp_path):
    m = MundoD13(tmp_path)
    _agenda(m)
    v = _v(m, arranque=True)
    v.revisar()
    v.revisar()
    assert len(m.dichos) == 1 and "llamar a Juan" in m.dichos[0] and "pagar el internet" in m.dichos[0]


def test_segundo_arranque_del_dia_repite_y_suma_lo_acumulado(tmp_path):
    m = MundoD13(tmp_path)
    _agenda(m)
    _v(m, arranque=True).revisar()
    m.crear("agrega sacar la ropa a mis pendientes")
    m.ahora += dt.timedelta(hours=1)
    _v(m, arranque=True).revisar()
    assert len(m.dichos) == 2 and "sacar la ropa" in m.dichos[1]
    _v(m, arranque=False).revisar()                      # sin arranque, el diario ya se hizo hoy
    assert len(m.dichos) == 2


def test_incluye_atrasado_ya_avisado_sin_repetirlo_como_vencido(tmp_path):
    m = MundoD13(tmp_path)
    r = m.crear("recuérdame pagar el agua en 1 hora")
    m.suspender(3)
    v = _v(m, diario=False)
    v.revisar()
    m.dichos[0].al_sonar(True)                           # ya avisado, sin completar
    m.ahora += dt.timedelta(days=1)
    w = _v(m, arranque=True)
    w.revisar()
    assert len(m.dichos) == 2 and "atrasado" in m.dichos[1] and "pagar el agua" in m.dichos[1]
    assert r.id and not m.almacen.activos()[0].hecho
