import json

import benchmarks.revisar_turnos as rt


def _jsonl(ruta, turnos):
    ruta.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in turnos), encoding="utf-8")


def test_leer_turnos(tmp_path):
    ruta = tmp_path / "turnos.jsonl"
    _jsonl(ruta, [{"archivo": "a.wav", "texto": "hola"}, {"archivo": "b.wav", "texto": "abro"}])
    turnos = rt.leer_turnos(ruta)
    assert [t["archivo"] for t in turnos] == ["a.wav", "b.wav"]


def test_pendientes_son_los_sin_correcto(tmp_path):
    turnos = [{"archivo": "a.wav", "texto": "hola", "correcto": "hola"},
              {"archivo": "b.wav", "texto": "abro"}]
    assert [t["archivo"] for t in rt.pendientes(turnos)] == ["b.wav"]


def test_marcar_enter_y_correccion_y_descartar():
    t = {"archivo": "a.wav", "texto": "abro youtube"}
    assert rt.marcar(t, "")["correcto"] == "abro youtube"
    assert rt.marcar(t, "x")["descartar"] is True
    assert rt.marcar(t, "abre youtube")["correcto"] == "abre youtube"
    assert "correcto" not in t  # no muta el original


def test_escribir_turnos_reescribe_y_no_deja_tmp(tmp_path):
    ruta = tmp_path / "turnos.jsonl"
    _jsonl(ruta, [{"archivo": "a.wav", "texto": "uno"}])
    rt.escribir_turnos(ruta, [{"archivo": "a.wav", "texto": "uno", "correcto": "uno"}])
    assert json.loads(ruta.read_text(encoding="utf-8")) == {"archivo": "a.wav", "texto": "uno", "correcto": "uno"}
    assert [p.name for p in tmp_path.iterdir()] == ["turnos.jsonl"]
