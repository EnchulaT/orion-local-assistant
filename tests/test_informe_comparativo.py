import pytest

from benchmarks import informe_comparativo as inf


def candidato(nombre, **cambios):
    base = {"nombre": nombre, "funcion": "conversacion", "calidad": 0.8, "exactitud": 0.8,
            "latencia_ms": 1000, "memoria_mib": 2000, "estabilidad": 1.0,
            "autorizado": True, "ejecucion_correcta": True}
    return {**base, **cambios}


def test_mas_puntos_es_mejor_tambien_en_latencia_y_memoria():
    r = inf.clasificar([candidato("lento", latencia_ms=2000, memoria_mib=4000), candidato("ligero")])
    assert [f["nombre"] for f in r["conversacion"]["puestos"]] == ["ligero", "lento"]
    lento = r["conversacion"]["puestos"][1]
    # latencia y memoria al doble valen la mitad: 35·0,8 + 10·0,8 + 30·0,5 + 15·0,5 + 10·1
    assert lento["puntos"] == pytest.approx(68.5)


def test_los_pesos_cambian_segun_la_funcion():
    exacto = candidato("exacto", funcion="herramientas", calidad=0.5, exactitud=1.0)
    bonito = candidato("bonito", funcion="herramientas", calidad=1.0, exactitud=0.5)
    r = inf.clasificar([bonito, exacto])
    assert r["herramientas"]["puestos"][0]["nombre"] == "exacto"


@pytest.mark.parametrize("cambio,motivo", [
    ({"memoria_mib": 9000}, "memoria"), ({"estabilidad": 0.5}, "estabilidad"),
    ({"autorizado": False}, "autorización"), ({"ejecucion_correcta": False}, "ejecución"),
])
def test_los_descartes_van_primero_y_con_motivo(cambio, motivo):
    r = inf.clasificar([candidato("malo", latencia_ms=1, **cambio), candidato("bueno")])["conversacion"]
    assert [f["nombre"] for f in r["puestos"]] == ["bueno"]
    assert motivo in r["descartados"][0]["motivo"]
    assert r["puestos"][0]["puntos"] == pytest.approx(91.0)   # el descartado no fija la escala


def test_empate_comparte_puesto():
    r = inf.clasificar([candidato("b"), candidato("a"), candidato("c", calidad=0.1)])["conversacion"]
    assert [(f["nombre"], f["puesto"]) for f in r["puestos"]] == [("a", 1), ("b", 1), ("c", 3)]


def test_una_metrica_ausente_no_se_inventa():
    incompleto = candidato("sin-nota")
    del incompleto["calidad"]
    r = inf.clasificar([incompleto])["conversacion"]
    assert not r["puestos"] and "falta calidad" in r["descartados"][0]["motivo"]


def test_el_informe_muestra_recursos():
    md = inf.a_markdown(inf.clasificar([candidato("x")]))
    assert "conversacion" in md and "2000" in md and "1000" in md
