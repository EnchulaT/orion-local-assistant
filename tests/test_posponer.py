"""D14: posponer la ocurrencia que acaba de avisar."""
import datetime as dt
from types import SimpleNamespace

from core.recordatorios import plazo_de_posponer
from tests.test_recuperacion import MundoD13
from tools import recordatorios as rec
from tools.registry import match_shortcut


def _ctx(m):
    rec._estado["almacen"] = m.almacen
    return SimpleNamespace(config={})


def test_plazo_de_posponer():
    a = dt.datetime(2026, 12, 16, 10, 0)
    assert plazo_de_posponer("avísame otra vez en diez minutos", a) == a + dt.timedelta(minutes=10)
    assert plazo_de_posponer("pospón eso media hora", a) == a + dt.timedelta(minutes=30)
    assert plazo_de_posponer("avísame otra vez", a) == a + dt.timedelta(minutes=10)    # por defecto


def test_el_plazo_original_deja_de_dispararse_y_el_nuevo_avisa_una_vez(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan en 1 hora")
    m.suspender(2)
    v = m.vigilante()
    v.revisar()
    m.dichos[0].al_sonar(True)
    out = rec.handle_posponer({"texto": "avísame otra vez en diez minutos"}, _ctx(m), ahora=m.ahora)
    assert out.startswith("SAY::")
    (r,) = m.almacen.activos()
    assert not r.avisado and not r.hecho
    v.revisar()
    assert len(m.dichos) == 1                       # el plazo original ya no dispara
    m.ahora += dt.timedelta(minutes=11)
    v.revisar()
    m.dichos[1].al_sonar(True)
    v.revisar()
    assert len(m.dichos) == 2


def test_con_dos_candidatos_pide_aclarar_y_conserva_ambos(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan en 1 hora")
    m.crear("recuérdame pagar el agua en 1 hora")
    m.suspender(2)
    m.vigilante().revisar()
    for d in m.dichos:
        d.al_sonar(True)
    out = rec.handle_posponer({"texto": "avísame otra vez en diez minutos"}, _ctx(m), ahora=m.ahora)
    assert "cuál" in out.lower() and "Juan" in out and "agua" in out
    assert len(m.almacen.activos()) == 2 and all(not r.hecho for r in m.almacen.activos())


def test_sin_referente_no_inventa(tmp_path):
    m = MundoD13(tmp_path)
    rec._estado["ultimos"] = []
    assert "No tengo" in rec.handle_posponer({"texto": "avísame otra vez"}, _ctx(m), ahora=m.ahora)


def test_atajo_de_voz():
    coincide = match_shortcut("avísame otra vez en diez minutos")
    assert coincide and "posponer" in str(coincide)
    crear = match_shortcut("recuérdame llamar a Juan en 10 minutos")
    assert crear and "posponer" not in str(crear)
