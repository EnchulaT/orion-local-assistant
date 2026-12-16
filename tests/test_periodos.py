"""D19: consulta por periodo con intervalos locales [inicio, fin)."""
import datetime as dt
from types import SimpleNamespace

from core.recordatorios import intervalo_de_periodo
from tests.test_recuperacion import MundoD13
from tools import recordatorios as rec

MIE = dt.datetime(2026, 12, 16, 10, 0)


def test_intervalos():
    assert intervalo_de_periodo("¿qué tengo hoy?", MIE) == (dt.datetime(2026, 12, 16), dt.datetime(2026, 12, 17))
    assert intervalo_de_periodo("mañana", MIE) == (dt.datetime(2026, 12, 17), dt.datetime(2026, 12, 18))
    assert intervalo_de_periodo("esta semana", MIE) == (dt.datetime(2026, 12, 14), dt.datetime(2026, 12, 21))
    assert intervalo_de_periodo("la próxima semana", MIE) == (dt.datetime(2026, 12, 21), dt.datetime(2026, 12, 28))
    assert intervalo_de_periodo("¿qué tengo?", MIE) is None
    # cruce de año y madrugada (a las 00:30 todavía es «ayer» para quien habla)
    assert intervalo_de_periodo("hoy", dt.datetime(2026, 12, 31, 12, 0)) == (dt.datetime(2026, 12, 31), dt.datetime(2027, 1, 1))
    assert intervalo_de_periodo("hoy", dt.datetime(2026, 12, 17, 0, 30)) == (dt.datetime(2026, 12, 16), dt.datetime(2026, 12, 17))


def _con(tmp_path, *cuando):
    m = MundoD13(tmp_path)
    for i, c in enumerate(cuando):
        r = m.almacen.agregar(rec.Recordatorio(texto=f"cosa{i}", cuando=c, app=None, al_volver=None, al_hablar=None), MIE)
    rec._estado["almacen"] = m.almacen
    return m


def _dice(m, frase, ahora=MIE):
    return rec.handle_listar({"texto": frase}, SimpleNamespace(config={}), ahora=ahora)


def test_semana_incluye_el_inicio_y_excluye_el_fin(tmp_path):
    m = _con(tmp_path, dt.datetime(2026, 12, 14, 0, 0), dt.datetime(2026, 12, 20, 23, 59), dt.datetime(2026, 12, 21, 0, 0))
    out = _dice(m, "¿qué tengo esta semana?")
    assert "cosa0" in out and "cosa1" in out and "cosa2" not in out


def test_proxima_semana_y_medianoche_de_hoy(tmp_path):
    m = _con(tmp_path, dt.datetime(2026, 12, 21, 0, 0), dt.datetime(2026, 12, 17, 0, 0), dt.datetime(2026, 12, 16, 23, 59))
    assert "cosa0" in _dice(m, "¿qué tengo la próxima semana?") and "cosa1" not in _dice(m, "¿qué tengo la próxima semana?")
    hoy = _dice(m, "¿qué tengo hoy?")
    assert "cosa2" in hoy and "cosa1" not in hoy
    manana = _dice(m, "¿qué tengo mañana?")
    assert "cosa1" in manana and "cosa2" not in manana


def test_repetir_tras_reinicio_da_lo_mismo(tmp_path):
    m = _con(tmp_path, dt.datetime(2026, 12, 18, 9, 0))
    a = _dice(m, "¿qué tengo esta semana?")
    rec._estado["almacen"] = None
    m2 = SimpleNamespace(config={"recordatorios_archivo": str(tmp_path / "a.db")})
    assert rec.handle_listar({"texto": "¿qué tengo esta semana?"}, m2, ahora=MIE) == a
