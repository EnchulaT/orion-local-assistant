import pytest

from benchmarks import linea_base_stt as lb
from benchmarks.metricas import errores_palabras

TERMINOS = ["Spotify", "Bad Bunny", "Orión"]


def test_c06_alineacion_cuenta_sustituciones_omisiones_e_inserciones():
    alin, ins = lb.alinear("pon bad bunny en youtube", "pon combat bunny en youtube ahora")
    assert alin == [("pon", "ok"), ("bad", "sub"), ("bunny", "ok"), ("en", "ok"), ("youtube", "ok")] and ins == 1
    alin, ins = lb.alinear("abre spotify", "spotify")
    assert alin == [("abre", "del"), ("spotify", "ok")] and ins == 0


@pytest.mark.parametrize("ref,hip", [("abre spotify", "ahora spotify"), ("no pongas la tele dos veces", "pongas tele dos"),
                                      ("hola", ""), ("uno dos tres", "uno dos tres cuatro"), ("¡Qué día, Orión!", "que dia orion")])
def test_c06_el_wer_de_la_alineacion_coincide_con_la_distancia_de_levenshtein(ref, hip):
    alin, ins = lb.alinear(ref, hip)
    errores = sum(e != "ok" for _, e in alin) + ins
    assert errores == errores_palabras(ref, hip)[0]


def test_c06_categorias_nombres_propios_numeros_y_negaciones():
    cats = lb.categorias("no pongas Bad Bunny en Spotify a las 3 ni dos veces", TERMINOS)
    assert cats == ["negacion", "otra", "nombre", "nombre", "otra", "nombre", "otra", "otra", "numero", "negacion", "numero", "otra"]
    assert lb.categorias("quiero 25 años", TERMINOS) == ["otra", "numero", "otra"]


def test_c06_resumen_por_categoria_y_sin_transcripciones():
    pares = [("abre spotify", "abre spotify"), ("no pongas bad bunny", "pongas combat bunny"), ("dos tres", "dos tres cuatro")]
    r = lb.resumir(pares, TERMINOS)
    assert r["frases"] == 3 and r["palabras"] == 8
    assert (r["sustituciones"], r["omisiones"], r["inserciones"]) == (1, 1, 1)
    assert r["wer_corpus"] == round(3 / 8, 4)
    c = r["categorias"]
    assert c["nombre"] == {"palabras": 3, "aciertos": 2, "acierto": round(2 / 3, 4)}
    assert c["negacion"]["acierto"] == 0.0 and c["numero"]["acierto"] == 1.0
    assert "hip" not in str(r) and "combat" not in str(r)                 # solo números, ninguna transcripción


def test_c06_resumen_vacio_no_divide_por_cero():
    r = lb.resumir([], TERMINOS)
    assert r["wer_corpus"] == 0.0 and r["categorias"]["numero"]["acierto"] is None
