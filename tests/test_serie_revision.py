"""R06: la revisión con modelo respeta `repite` (diaria, semanal, mensual) y la siguiente ocurrencia no se duplica."""
import datetime as dt
import json
import threading
from types import SimpleNamespace

import pytest

from core.agenda_sqlite import AlmacenSQLite
from core.recordatorios import Almacen, interpretar, repetir_de
from core.trabajos import Procesador
from llm import llamacpp
from tools.recordatorios import Vigilante

AHORA = dt.datetime(2026, 12, 16, 10, 0)             # miércoles
CFG = {"recordatorios_sintetizar": True, "encargar_modelo": __file__, "llm_backend": "llamacpp",
       "ram_limite_mib": 10**9, "encargar_max_pasos": 3}


def _modelo(monkeypatch, responder):
    """Servidor falso: `responder(esquema, datos)` da el JSON del modelo."""
    vistos = []

    class Srv:
        def chat(self, messages, options=None, esquema=None, **kw):
            datos = json.loads(messages[-1]["content"])
            vistos.append((esquema, datos))
            return {"message": {"content": json.dumps(responder(esquema, datos))}}

        def detener(self):
            pass
    monkeypatch.setattr(llamacpp, "servidor_trabajador", lambda cfg: Srv())
    return vistos


def _revisar(almacen, r):
    return Procesador(CFG, almacen)("recordatorio", r.literal or r.texto, {"id": r.id, "nota": r.texto})


@pytest.mark.parametrize("frase,esperado", [
    ("recuérdame que tengo que tomar la pastilla todos los días a las 8", "diaria"),
    ("recuérdame que tengo que regar las plantas todos los lunes a las 8", "semanal"),
    ("recuérdame que tengo que pagar el arriendo el 31 de cada mes a las 9", "mensual:31"),
    ("recuérdame que tengo que llamar a Juan mañana a las 3", ""),
])
def test_la_serie_llega_al_modelo_y_se_conserva(tmp_path, monkeypatch, frase, esperado):
    a = AlmacenSQLite(str(tmp_path / "a.db"))
    r = a.agregar(interpretar(frase, AHORA), AHORA)
    assert repetir_de(r.repite) == esperado
    vistos = _modelo(monkeypatch, lambda esq, d: {"que": d["nota"], "cuando": d["cuando"], "repetir": d["repetir"]})
    _revisar(a, r)
    esquema, datos = vistos[0]
    assert datos["repetir"] == esperado and esquema["properties"]["repetir"]["enum"] == [esperado]
    despues = a.activos()[0]
    assert (despues.repite, despues.cuando, despues.serie) == (r.repite, r.cuando, r.serie)


def test_el_modelo_no_puede_cambiar_la_serie(tmp_path, monkeypatch):
    a = AlmacenSQLite(str(tmp_path / "a.db"))
    r = a.agregar(interpretar("recuérdame que tengo que pagar el arriendo el 31 de cada mes a las 9", AHORA), AHORA)
    _modelo(monkeypatch, lambda esq, d: {"que": d["nota"], "cuando": d["cuando"], "repetir": "diaria"})
    with pytest.raises(ValueError):
        _revisar(a, r)
    assert a.activos()[0].repite == r.repite and a.activos()[0].texto == r.texto


@pytest.mark.parametrize("nota", ["no tomar la pastilla de las 8", "tomar 2 pastillas a las 8"])
def test_la_revision_no_pierde_negaciones_numeros_ni_hora(tmp_path, monkeypatch, nota):
    a = AlmacenSQLite(str(tmp_path / "a.db"))
    r = a.agregar(interpretar(f"recuérdame que tengo que {nota} todos los días", AHORA), AHORA)
    _modelo(monkeypatch, lambda esq, d: {"que": esq["properties"]["que"]["enum"][0],      # la opción más corta
                                          "cuando": d["cuando"], "repetir": d["repetir"]})
    texto = _revisar(a, r)
    assert ("no " in texto) == ("no " in nota) and ("2" in texto) == ("2" in nota)
    assert a.activos()[0].repite == {"tipo": "diaria"}


def test_fin_de_mes_conserva_el_dia_31_tras_febrero():
    r = interpretar("recuérdame pagar el 31 de cada mes a las 9", AHORA)
    c = dt.datetime(2027, 1, 31, 9, 0)
    from core.recordatorios import siguiente_ocurrencia
    f = siguiente_ocurrencia(c, r.repite, c)
    assert f == dt.datetime(2027, 2, 28, 9, 0)
    assert siguiente_ocurrencia(f, r.repite, f) == dt.datetime(2027, 3, 31, 9, 0)


@pytest.mark.parametrize("sqlite", [True, False])
def test_dos_revisiones_concurrentes_no_duplican_la_siguiente(tmp_path, sqlite):
    a = AlmacenSQLite(str(tmp_path / "a.db")) if sqlite else Almacen(str(tmp_path / "a.json"))
    r = a.agregar(interpretar("recuérdame tomar la pastilla todos los días a las 8", AHORA), AHORA)
    ahora = dt.datetime.fromisoformat(r.cuando) + dt.timedelta(minutes=1)
    pres = SimpleNamespace(actualizar=lambda: None, presente=lambda: True, ventana=("", ""),
                           marcar_actividad=lambda: None)
    vigs = [Vigilante(a, lambda t: None, pres, resumen_del_dia=False, reloj=lambda: ahora) for _ in range(2)]
    puerta = threading.Barrier(8)

    def correr(v):
        puerta.wait()
        v._encadenar(r, ahora)
    hilos = [threading.Thread(target=correr, args=(vigs[i % 2],)) for i in range(8)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    serie = r.serie or r.id
    todos = [x for x in [*a.activos(), *a.historicos()] if (x.serie or x.id) == serie]
    assert len(todos) == 2 and len({x.cuando for x in todos}) == 2
