import json
import urllib.error
import urllib.request

import pytest

from core import memoria_larga as ml
from core import memoria_tipos as mt
from ui.tablero import Tablero


@pytest.fixture
def tablero(tmp_path):
    mem = str(tmp_path / "m.db")
    mt.recordar_tipado("mi gata se llama Luna", "personal", mem, procedencia="voz")
    mt.recordar_tipado("vivo en Cali", "personal", mem, procedencia="voz")
    t = Tablero(0, str(tmp_path / "t.jsonl"), None, mem).iniciar()
    yield t, mem
    t.detener()


def _post(t, cuerpo, origen=True, tipo="application/json"):
    puerto = t.httpd.server_port
    cab = {"Content-Type": tipo}
    if origen:
        cab["Origin"] = f"http://127.0.0.1:{puerto}"
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/recuerdo", json.dumps(cuerpo).encode(), cab, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


def test_j03_corregir_persiste_deja_historial_reindexa_y_sube_la_version(tablero):
    t, mem = tablero
    v0 = mt.version(mem)
    ident = next(r["id"] for r in mt.revisables(mem) if "Luna" in r["texto"])
    assert mt.corregir(ident, "mi gata se llama Mora", mem, ahora=10.0)
    assert ml.buscar("gata Mora", 3, mem) == ["mi gata se llama Mora"] and ml.buscar("Luna", 3, mem) == []
    assert mt.version(mem) == v0 + 1
    [h] = mt.historial(mem, ident)
    assert (h["antes"], h["despues"], h["autor"], h["cuando"]) == ("mi gata se llama Luna", "mi gata se llama Mora", "tablero", 10.0)
    assert mt.revisables(mem)[0]["procedencia"] == "corregido por tablero"


def test_j03_validaciones(tablero):
    _, mem = tablero
    a, b = (r["id"] for r in mt.revisables(mem))
    with pytest.raises(ValueError):
        mt.corregir(a, "  ", mem)
    with pytest.raises(ValueError):
        mt.corregir(a, "vivo en Cali", mem)                                      # duplicaría a otro
    with pytest.raises(KeyError):
        mt.corregir(999, "x", mem)
    assert mt.corregir(a, "mi gata se llama Luna.", mem) is False                # sin cambio no sube versión


def test_j03_por_http_edita_y_el_tablero_expone_la_version(tablero):
    t, mem = tablero
    ident = mt.revisables(mem)[0]["id"]
    v0 = t.datos()["memoria_version"]
    codigo, cuerpo = _post(t, {"id": ident, "texto": "mi gato se llama Max"})
    assert codigo == 200 and cuerpo["ok"] and cuerpo["memoria_version"] == v0 + 1
    datos = t.datos()
    assert datos["recuerdos"][0]["texto"] == "mi gato se llama Max" and datos["memoria_version"] == v0 + 1


def test_j03_http_rechaza_sin_origen_propio_o_sin_json_y_errores_dan_400(tablero):
    t, mem = tablero
    ident = mt.revisables(mem)[0]["id"]
    assert _post(t, {"id": ident, "texto": "x"}, origen=False)[0] == 403
    assert _post(t, {"id": ident, "texto": "x"}, tipo="text/plain")[0] == 403
    assert _post(t, {"id": 999, "texto": "x"})[0] == 400
    assert _post(t, {"texto": "x"})[0] == 400
    assert mt.revisables(mem)[0]["texto"] == "mi gata se llama Luna"


def test_j03_borrar_deja_constancia(tablero):
    _, mem = tablero
    ident = mt.revisables(mem)[0]["id"]
    v0 = mt.version(mem)
    assert mt.borrar(ident, mem, ahora=5.0) and not mt.borrar(ident, mem)
    assert mt.historial(mem, ident)[-1]["accion"] == "borrar" and mt.version(mem) == v0 + 1
    assert ml.buscar("Luna", 3, mem) == []
