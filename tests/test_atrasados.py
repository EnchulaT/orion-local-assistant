"""D20: consulta de atrasados, separando lo que vence justo ahora."""
import datetime as dt
from types import SimpleNamespace

from core.recordatorios import Recordatorio
from tests.test_recuperacion import MundoD13
from tools import recordatorios as rec
from tools.registry import match_shortcut

AHORA = dt.datetime(2026, 12, 16, 10, 0, 30)


def _mundo(tmp_path, **cosas):
    m = MundoD13(tmp_path)
    for texto, cuando in cosas.items():
        m.almacen.agregar(Recordatorio(texto=texto.replace("_", " "), cuando=cuando, app=None, al_volver=None,
                                       al_hablar=None), AHORA)
    rec._estado["almacen"] = m.almacen
    return m


def _dice(frase="¿qué me falta por hacer?"):
    return rec.handle_listar({"texto": frase}, SimpleNamespace(config={}), ahora=AHORA)


def test_separa_atrasados_de_lo_que_vence_justo_ahora(tmp_path):
    _mundo(tmp_path, pagar_el_agua=dt.datetime(2026, 12, 15, 9, 0), llamar_a_Juan=dt.datetime(2026, 12, 16, 10, 0),
           sacar_la_ropa=dt.datetime(2026, 12, 16, 18, 0))
    out = _dice()
    atrasado, justo = out.split("justo ahora")[0], out.split("justo ahora")[1]
    assert "pagar el agua" in atrasado and "llamar a Juan" not in atrasado
    assert "llamar a Juan" in justo and "sacar la ropa" not in out


def test_nada_atrasado(tmp_path):
    _mundo(tmp_path, sacar_la_ropa=dt.datetime(2026, 12, 16, 18, 0))
    assert "No tienes nada atrasado" in _dice()


def test_avisado_pero_no_hecho_sigue_atrasado_y_hecho_no(tmp_path):
    m = _mundo(tmp_path, pagar_el_agua=dt.datetime(2026, 12, 15, 9, 0), llamar_a_Juan=dt.datetime(2026, 12, 15, 8, 0))
    a, b = m.almacen.activos()
    m.almacen.marcar(a.id, avisado=True)
    m.almacen.marcar(b.id, hecho=True)
    out = _dice()
    assert a.texto in out and b.texto not in out


def test_repetir_tras_reinicio_es_igual(tmp_path):
    m = _mundo(tmp_path, pagar_el_agua=dt.datetime(2026, 12, 15, 9, 0))
    a = _dice()
    rec._estado["almacen"] = None
    ctx = SimpleNamespace(config={"recordatorios_archivo": str(tmp_path / "a.db")})
    assert rec.handle_listar({"texto": "¿qué me falta por hacer?"}, ctx, ahora=AHORA) == a


def test_atajo():
    assert match_shortcut("¿qué me falta por hacer?")[0] == "listar_recordatorios"
