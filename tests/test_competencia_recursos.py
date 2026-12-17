from benchmarks import competencia_recursos as c


def test_e27_percentil_y_resumen():
    assert c.percentil([1, 2, 3, 4, 100], 95) == 100 and c.percentil([], 50) is None
    r = c.resumir([1.0, 1.0, 1.0, 5.0], fallos=1, referencia=1.0)
    assert r["n"] == 4 and r["p50"] == 1.0 and r["fallos"] == 1 and r["perdidas"] == 2   # el fallo y el que pasa del doble


def test_e27_correr_ejecuta_en_hilos_y_cuenta_fallos():
    llamadas = {"a": 0}

    def a():
        llamadas["a"] += 1

    def b():
        raise RuntimeError("falla")
    datos, pico = c.correr({"a": a, "b": b}, 0.2, lambda: [])
    assert llamadas["a"] > 0 and len(datos["a"][0]) == llamadas["a"] and datos["b"][1] > 0 and pico == 0.0
