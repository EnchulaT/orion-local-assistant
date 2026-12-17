"""E04: esquemas y corpus de herramientas; los ejecutores reales no se llaman."""
import pytest

from benchmarks.corpus_herramientas import (EjecutorSimulado, cargar_corpus, esquemas_registro,
                                             extraer_esquemas, guardar_esquemas, validar_corpus)


def _esquema(nombre, propiedades=None, requeridos=None):
    return {"type": "function", "function": {
        "name": nombre, "description": nombre,
        "parameters": {"type": "object", "properties": propiedades or {},
                       "required": requeridos or []}}}


def _caso(ident, texto, esperado, args=None, abstencion=False):
    return {"id": ident, "categoria": "conversacion" if abstencion else "prueba",
            "texto": texto, "esperado": esperado, "args": args or {}, "abstencion": abstencion}


def test_corpus_real_cubre_las_38_herramientas_y_simula_sin_efectos():
    corpus = cargar_corpus()
    casos = corpus["casos"]
    assert corpus["resumen"]["casos"] == 71
    assert corpus["resumen"]["herramientas"] == 59
    assert corpus["resumen"]["abstenciones"] == 6
    esperadas = {c["esperado"] for c in casos if not c["abstencion"]}
    assert esperadas == {s["function"]["name"] for s in esquemas_registro()}
    assert corpus["meta"]["comparacion_args"] == "subconjunto"
    simulado = EjecutorSimulado()
    for caso in casos:
        if not caso["abstencion"]:
            simulado.ejecutar(caso["esperado"], caso["args"])
    assert len(simulado.llamadas) == 65
    assert all(f["simulado"] for f in [simulado.ejecutar("get_time")])


def test_extraer_esquemas_y_guardarlos(tmp_path):
    datos = extraer_esquemas()
    assert datos["version"] == 1 and datos["total"] == 59
    nombres = [s["function"]["name"] for s in datos["esquemas"]]
    assert nombres == sorted(nombres) and "crear_recordatorio" in nombres
    ruta = tmp_path / "esquemas.json"
    guardar_esquemas(ruta)
    assert '"total": 59' in ruta.read_text(encoding="utf-8")


def test_validar_rechaza_argumentos_incorrectos_y_herramienta_desconocida():
    esquemas = [_esquema("get_time"), _esquema("calculate",
                                              {"expression": {"type": "string"}}, ["expression"])]
    base = [
        _caso("A", "¿qué hora es?", "get_time"),
        _caso("B", "¿cuánto es 2+2?", "calculate", {"expression": "2+2"}),
        _caso("C", "hola", None, abstencion=True),
    ]
    assert validar_corpus(base, esquemas)["herramientas"] == 2
    with pytest.raises(ValueError, match="falta el argumento requerido"):
        validar_corpus([*base, _caso("D", "calcula 3+3", "calculate", {})], esquemas)
    with pytest.raises(ValueError, match="debe ser texto"):
        validar_corpus([*base, _caso("D", "calcula 3+3", "calculate", {"expression": 5})], esquemas)
    with pytest.raises(ValueError, match="herramienta desconocida"):
        validar_corpus([*base, _caso("D", "inventa algo", "no_existe")], esquemas)


def test_validar_rechaza_cobertura_texto_repetido_y_abstencion_con_tool():
    esquemas = [_esquema("get_time"), _esquema("contar_chiste")]
    base = [
        _caso("A", "¿qué hora es?", "get_time"),
        _caso("B", "cuéntame un chiste", "contar_chiste"),
        _caso("C", "hola", None, abstencion=True),
    ]
    assert validar_corpus(base, esquemas)["casos"] == 3
    with pytest.raises(ValueError, match="sin caso positivo"):
        validar_corpus([base[0], base[2]], esquemas)
    with pytest.raises(ValueError, match="texto repetido"):
        validar_corpus([*base, _caso("D", "¿QUÉ HORA ES?", "get_time")], esquemas)
    with pytest.raises(ValueError, match="abstención no lleva"):
        validar_corpus([*base, _caso("D", "hola otra vez", "get_time", {"x": 1}, abstencion=True)],
                       esquemas)


def test_ejecutor_simulado_no_es_un_handler_real():
    simulado = EjecutorSimulado()
    assert simulado.ejecutar("get_time") == {"simulado": True, "herramienta": "get_time"}
    assert simulado.llamadas == [{"herramienta": "get_time", "args": {}}]
    with pytest.raises(ValueError, match="desconocida"):
        simulado.ejecutar("no_existe")
    with pytest.raises(ValueError, match="requerido"):
        simulado.ejecutar("calculate", {})
