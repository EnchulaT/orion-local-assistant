import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from core import transcripciones as tr
from ui.tablero import Tablero

TURNO = {"fecha": "2026-12-17T10:00:00-05:00", "origen": "voz", "texto": "pon mussica", "motor": "nemotron", "estado": "completo",
         "ruta": "x", "ms": {}, "acciones": [], "despertar": None, "procesos": [], "rss_mib": 1.0}


@pytest.fixture
def tablero(tmp_path):
    jsonl = tmp_path / "t.jsonl"
    jsonl.write_text(json.dumps(TURNO) + "\n")
    tab = Tablero(0, str(jsonl), None, None, str(tmp_path / "c.db")).iniciar()
    yield tab, str(tmp_path / "c.db")
    tab.detener()


def _post(tab, ruta, cuerpo):
    p = tab.httpd.server_port
    req = urllib.request.Request(f"http://127.0.0.1:{p}{ruta}", json.dumps(cuerpo).encode(),
                                 {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{p}"}, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_c13_el_id_es_estable_y_la_correccion_sube_de_version(tmp_path):
    db = str(tmp_path / "c.db")
    ident = tr.id_turno(TURNO)
    assert ident == tr.id_turno(dict(TURNO)) and tr.actual(ident, db) == (0, None)
    assert tr.corregir(ident, TURNO["texto"], "pon música", 0, db) == 1
    assert tr.corregir(ident, TURNO["texto"], "pon  música  salsa", 1, db) == 2
    assert tr.actual(ident, db) == (2, "pon música salsa")
    assert [h["corregido"] for h in tr.historial(ident, db)] == ["pon música", "pon música salsa"]


def test_c13_version_vieja_y_texto_vacio_se_rechazan(tmp_path):
    db = str(tmp_path / "c.db")
    ident = tr.id_turno(TURNO)
    tr.corregir(ident, "x", "uno", 0, db)
    with pytest.raises(tr.VersionVieja):
        tr.corregir(ident, "x", "dos", 0, db)
    with pytest.raises(ValueError):
        tr.corregir(ident, "x", "   ", 1, db)
    assert tr.actual(ident, db) == (1, "uno")


def test_c13_por_http_edicion_recarga_y_conflicto(tablero):
    tab, db = tablero
    t = tab.datos()["turnos"][0]
    assert (t["version"], t["texto_corregido"]) == (0, None)
    assert _post(tab, "/transcripcion", {"id": t["id"], "version": 0, "texto": "pon música"}) == (200, {"ok": True, "version": 1})
    otra = tab.datos()["turnos"][0]                                      # «recarga»: persiste
    assert (otra["version"], otra["texto_corregido"], otra["texto"]) == (1, "pon música", "pon mussica")
    codigo, cuerpo = _post(tab, "/transcripcion", {"id": t["id"], "version": 0, "texto": "otra"})
    assert codigo == 409 and "recarga" in cuerpo["error"]
    assert _post(tab, "/transcripcion", {"id": "inexistente", "version": 0, "texto": "x"})[0] == 400
    assert _post(tab, "/transcripcion", {"id": t["id"], "version": 1, "texto": ""})[0] == 400


def test_c13_corregir_no_incorpora_nada_a_evaluacion_ni_entrenamiento_sin_marca(tmp_path):
    db = str(tmp_path / "c.db")
    ident = tr.id_turno(TURNO)
    tr.corregir(ident, "pon mussica", "pon música", 0, db)
    assert tr.para_entrenamiento(db) == [] and tr.para_evaluacion(db) == []
    tr.marcar_entrenamiento(ident, db)
    assert tr.para_entrenamiento(db) == [(ident, "pon mussica", "pon música")]
    assert tr.para_evaluacion(db) == []                                  # nunca, ni marcado
    with pytest.raises(KeyError):
        tr.marcar_entrenamiento("sin_correccion", db)


def test_c13_el_modulo_no_escribe_en_el_corpus():
    fuente = Path(tr.__file__).read_text()
    assert "benchmarks" not in fuente
    assert "open(" not in fuente and "write_" not in fuente
