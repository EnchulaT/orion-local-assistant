"""D17: repetición diaria y semanal; cada ocurrencia es un registro con identidad propia."""
import datetime as dt

from core.recordatorios import interpretar, siguiente_ocurrencia
from tests.test_recuperacion import MundoD13

A = dt.datetime(2026, 12, 16, 10, 0)        # miércoles


def test_interpreta_todos_los_lunes_y_cada_dia():
    r = interpretar("recuérdame sacar la basura todos los lunes a las 8 de la mañana", A)
    assert r.texto == "sacar la basura" and r.cuando == dt.datetime(2026, 12, 21, 8, 0)
    assert r.repite == {"tipo": "semanal"}
    d = interpretar("recuérdame tomar la pastilla todos los días a las 9 de la noche", A)
    assert d.texto == "tomar la pastilla" and d.cuando == dt.datetime(2026, 12, 16, 21, 0)
    assert d.repite == {"tipo": "diaria"}
    assert interpretar("recuérdame llamar a Juan mañana", A).repite is None


def test_siguiente_cruza_semana_y_salta_lo_perdido():
    lunes = dt.datetime(2026, 12, 21, 8, 0)
    assert siguiente_ocurrencia(lunes, {"tipo": "semanal"}, lunes) == dt.datetime(2026, 12, 28, 8, 0)
    assert siguiente_ocurrencia(lunes, {"tipo": "semanal"}, lunes + dt.timedelta(days=20)) == dt.datetime(2027, 1, 11, 8, 0)
    assert siguiente_ocurrencia(lunes, {"tipo": "diaria"}, lunes + dt.timedelta(hours=1)) == dt.datetime(2026, 12, 22, 8, 0)


def test_al_vencer_nace_la_siguiente_con_otro_id_y_la_misma_serie(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame sacar la basura todos los lunes a las 8 de la mañana")
    m.ahora = dt.datetime(2026, 12, 21, 8, 5)
    v = m.vigilante()
    v.revisar()
    activos = sorted(m.almacen.activos(), key=lambda r: r.cuando)
    assert len(activos) == 2 and activos[0].id != activos[1].id and activos[0].serie == activos[1].serie
    assert activos[1].cuando == "2026-12-28T08:00" and not activos[1].avisado and activos[1].repite


def test_reinicios_y_revisiones_repetidas_no_duplican(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame sacar la basura todos los lunes a las 8 de la mañana")
    m.ahora = dt.datetime(2026, 12, 21, 8, 5)
    for _ in range(3):
        v = m.vigilante()
        v.revisar()
        v.revisar()
    assert len(m.almacen.activos()) == 2


def test_completar_antes_del_aviso_no_mata_la_serie(tmp_path):
    m = MundoD13(tmp_path)
    r = m.crear("recuérdame sacar la basura todos los lunes a las 8 de la mañana")
    m.almacen.marcar(r.id, hecho=True)
    m.ahora = dt.datetime(2026, 12, 21, 8, 5)
    m.vigilante().revisar()
    assert m.almacen.activos() == []                 # lo completado no se resucita...
    r2 = m.crear("recuérdame sacar la basura todos los lunes a las 8 de la mañana")
    m.ahora = dt.datetime(2026, 12, 28, 8, 5)
    m.vigilante().revisar()
    assert any(x.cuando == "2027-01-04T08:00" for x in m.almacen.activos())
    assert r2.id


def test_suspension_de_semanas_da_un_solo_aviso_y_una_sola_siguiente(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame sacar la basura todos los lunes a las 8 de la mañana")
    m.ahora = dt.datetime(2027, 1, 7, 9, 0)
    m.vigilante().revisar()
    assert len(m.dichos) == 1
    assert sorted(r.cuando for r in m.almacen.activos()) == ["2026-12-21T08:00", "2027-01-11T08:00"]
