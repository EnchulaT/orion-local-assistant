"""D15: cambiar fecha y hora conservando lo que no se pidió cambiar."""
import datetime as dt
from types import SimpleNamespace

from core.recordatorios import nueva_fecha
from tests.test_recuperacion import MundoD13
from tools import recordatorios as rec
from tools.registry import match_shortcut

A = dt.datetime(2026, 12, 16, 10, 0)        # miércoles


def _ctx(m):
    rec._estado["almacen"] = m.almacen
    return SimpleNamespace(config={})


def test_solo_el_dia_conserva_la_hora_y_solo_la_hora_conserva_el_dia():
    anterior = dt.datetime(2026, 12, 17, 15, 30)
    assert nueva_fecha("pásalo para el viernes", A, anterior) == dt.datetime(2026, 12, 18, 15, 30)
    assert nueva_fecha("cámbialo a las 5 de la tarde", A, anterior) == dt.datetime(2026, 12, 17, 17, 0)
    assert nueva_fecha("pásalo para el viernes a las 8 de la mañana", A, anterior) == dt.datetime(2026, 12, 18, 8, 0)
    assert nueva_fecha("pásalo", A, anterior) is None            # no dijo cuándo


def test_pasalo_para_el_viernes_mueve_lo_recien_avisado(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan mañana a las 3")
    m.suspender(30)
    v = m.vigilante()
    v.revisar()
    m.dichos[0].al_sonar(True)
    out = rec.handle_reprogramar({"texto": "pásalo para el viernes"}, _ctx(m), ahora=m.ahora)
    assert out.startswith("SAY::")
    (r,) = m.almacen.activos()
    assert not r.avisado and r.cuando.endswith("T15:00") and dt.datetime.fromisoformat(r.cuando).weekday() == 4
    assert dt.datetime.fromisoformat(r.cuando) > m.ahora
    v.revisar()
    assert len(m.dichos) == 1


def test_por_nombre_sin_referente(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame pagar el agua mañana a las 3")
    m.crear("recuérdame llamar a Juan mañana a las 4")
    rec._estado["ultimos"] = []
    out = rec.handle_reprogramar({"texto": "cambia lo de pagar el agua para el viernes"}, _ctx(m), ahora=m.ahora)
    assert out.startswith("SAY::Listo")
    cuandos = {r.texto: r.cuando for r in m.almacen.activos()}
    assert cuandos["llamar a Juan"].endswith("T16:00") and "pagar el agua" in "".join(cuandos)


def test_varios_destinos_pregunta_y_no_toca_nada(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan en 1 hora")
    m.crear("recuérdame pagar el agua en 1 hora")
    m.suspender(2)
    m.vigilante().revisar()
    antes = {r.id: r.cuando for r in m.almacen.activos()}
    out = rec.handle_reprogramar({"texto": "pásalo para el viernes"}, _ctx(m), ahora=m.ahora)
    assert "cuál" in out.lower()
    assert {r.id: r.cuando for r in m.almacen.activos()} == antes


def test_sin_fecha_pregunta_cuando(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan en 1 hora")
    m.suspender(2)
    m.vigilante().revisar()
    m.dichos[0].al_sonar(True)
    assert "cuándo" in rec.handle_reprogramar({"texto": "pásalo"}, _ctx(m), ahora=m.ahora).lower()


def test_atajo():
    assert match_shortcut("pásalo para el viernes")[0] == "reprogramar_recordatorio"
