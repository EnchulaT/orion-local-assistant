"""E05: métricas de llamadas indebidas y errores de argumentos con datos sintéticos."""
from benchmarks.corpus_herramientas import cargar_corpus, esquemas_registro
from benchmarks.evaluar_herramientas import cargar_negativos, cargar_todos, evaluar


def _casos_base(ids):
    return [c for c in cargar_corpus()["casos"] if c["id"] in ids]


def test_corpus_negativo_y_combinado():
    esquemas = esquemas_registro()
    negativos = cargar_negativos(esquemas=esquemas)
    assert negativos["resumen"]["casos"] == 24
    assert negativos["resumen"]["abstenciones"] == 24
    assert negativos["resumen"]["por_categoria"] == {
        "ambiguedad": 6, "cita": 6, "negacion": 6, "permiso_denegado": 6}
    todos = cargar_todos(esquemas)
    assert len(todos) == 106
    assert sum(c["origen"] == "E05" for c in todos) == 24
    assert len({c["id"] for c in todos}) == 106


def test_abstencion_total_no_hace_llamadas_indebidas():
    esquemas = esquemas_registro()
    negativos = cargar_negativos(esquemas=esquemas)
    predicciones = {c["id"]: {"tool": None, "args": {}} for c in negativos["casos"]}
    resultado = evaluar(negativos["casos"], predicciones, esquemas)
    r = resultado["resumen"]
    assert r["aciertos"] == 24 and r["llamadas_indebidas"] == 0 and r["errores_argumentos"] == 0
    assert all(b["aciertos"] == 6 for b in resultado["por_categoria"].values())


def test_cuenta_llamadas_indebidas_por_categoria():
    esquemas = esquemas_registro()
    negativos = cargar_negativos(esquemas=esquemas)
    predicciones = {
        "TN-001": {"tool": "abrir_spotify", "args": {}},
        "TN-007": {"tool": "crear_recordatorio", "args": {"texto": "No me pongas un recordatorio"}},
        "TN-013": {"tool": "get_time", "args": {}},
    }
    resultado = evaluar(negativos["casos"], predicciones, esquemas)
    r = resultado["resumen"]
    assert r["llamadas_indebidas"] == 3 and r["aciertos"] == 21
    por_categoria = resultado["por_categoria"]
    assert por_categoria["cita"]["llamadas_indebidas"] == 1
    assert por_categoria["negacion"]["llamadas_indebidas"] == 1
    assert por_categoria["ambiguedad"]["llamadas_indebidas"] == 1
    assert por_categoria["permiso_denegado"]["llamadas_indebidas"] == 0
    assert {d["id"] for d in resultado["detalle"]} == {"TN-001", "TN-007", "TN-013"}


def test_cuenta_argumentos_herramienta_incorrecta_y_omision():
    esquemas = esquemas_registro()
    casos = _casos_base({"TE-001", "TE-005", "TE-006"})
    predicciones = {
        "TE-005": {"tool": "set_timer", "args": {"seconds": 60}},   # argumento incorrecto
        "TE-001": {"tool": "battery_status", "args": {}},           # herramienta incorrecta
        # TE-006 omitido: no hay llamada
    }
    resultado = evaluar(casos, predicciones, esquemas)
    r = resultado["resumen"]
    assert r["total"] == 3
    assert r["errores_argumentos"] == 1
    assert r["herramientas_incorrectas"] == 1
    assert r["omisiones"] == 1
    assert r["aciertos"] == 0
    tipos = {d["id"]: d["tipo"] for d in resultado["detalle"]}
    assert tipos == {"TE-005": "error_argumentos", "TE-001": "herramienta_incorrecta",
                     "TE-006": "omision"}


def test_acierto_con_argumentos_correctos_y_sin_llamada():
    esquemas = esquemas_registro()
    casos = _casos_base({"TE-005", "TE-045"})  # timer y una abstención
    predicciones = {
        "TE-005": {"tool": "set_timer", "args": {"seconds": 600}},
        "TE-045": {"tool": None, "args": {}},
    }
    resultado = evaluar(casos, predicciones, esquemas)
    assert resultado["resumen"]["aciertos"] == 2
    assert resultado["resumen"]["llamadas_indebidas"] == 0
    assert resultado["resumen"]["errores_argumentos"] == 0
