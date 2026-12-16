import json

import pytest

from benchmarks import comparador_ciego as c

RESPUESTAS = {"CE-01": {"modelo-x": "uno", "modelo-y": "dos"}, "CE-02": {"modelo-x": "tres", "modelo-y": "cuatro"}}


def test_la_semilla_reconstruye_la_misma_mezcla_sin_importar_el_orden_de_entrada():
    al_reves = {k: dict(reversed(list(v.items()))) for k, v in reversed(list(RESPUESTAS.items()))}
    assert c.mezclar(RESPUESTAS, 7) == c.mezclar(al_reves, 7)
    hoja, clave = c.mezclar(RESPUESTAS, 7)
    assert {caso: {letra: RESPUESTAS[caso][m] for letra, m in clave[caso].items()} for caso in clave} == hoja


def test_no_se_mezclan_respuestas_incompletas():
    with pytest.raises(ValueError, match="CE-02"):
        c.mezclar({**RESPUESTAS, "CE-02": {"modelo-x": "tres"}}, 1)


def test_la_hoja_no_revela_modelos_y_la_clave_va_aparte(tmp_path):
    c.preparar(RESPUESTAS, 3, tmp_path / "hoja", tmp_path / "privado")
    publico = "".join(p.read_text() for p in (tmp_path / "hoja").iterdir())
    assert "modelo-" not in publico and '"semilla"' not in publico
    assert json.loads((tmp_path / "privado/clave.json").read_text())["semilla"] == 3


def test_no_pisa_una_evaluacion_empezada(tmp_path):
    c.preparar(RESPUESTAS, 3, tmp_path / "hoja", tmp_path / "privado")
    with pytest.raises(FileExistsError):
        c.preparar(RESPUESTAS, 4, tmp_path / "hoja", tmp_path / "privado")


def test_la_clave_solo_se_abre_con_todas_las_notas(tmp_path):
    hoja, privado = tmp_path / "hoja", tmp_path / "privado"
    c.preparar(RESPUESTAS, 3, hoja, privado)
    with pytest.raises(ValueError, match="sin nota"):
        c.revelar(hoja, privado)
    notas = json.loads((hoja / "puntuaciones.json").read_text())
    _, clave = c.mezclar(RESPUESTAS, 3)
    for caso, letras in notas.items():
        for letra in letras:
            letras[letra] = 5 if clave[caso][letra] == "modelo-x" else 2
    (hoja / "puntuaciones.json").write_text(json.dumps(notas))
    assert c.revelar(hoja, privado) == {"modelo-x": {"n": 2, "media": 5.0}, "modelo-y": {"n": 2, "media": 2.0}}


def test_una_clave_de_otra_hoja_se_rechaza(tmp_path):
    c.preparar(RESPUESTAS, 3, tmp_path / "a", tmp_path / "ka")
    c.preparar({"CE-09": RESPUESTAS["CE-01"]}, 3, tmp_path / "b", tmp_path / "kb")
    with pytest.raises(ValueError, match="no corresponde"):
        c.revelar(tmp_path / "a", tmp_path / "kb")
