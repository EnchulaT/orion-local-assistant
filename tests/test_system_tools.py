"""Tools del sistema: la calculadora segura y los atajos de hora y batería."""
import pytest

import tools
from tools.registry import _corregir_stt
from tools.system_tools import _etiqueta_util, safe_eval_math


@pytest.mark.parametrize("expr, valor", [
    ("542*3", 1626), ("√(16)+2^3", 12), ("**sqrt(1750)", 1750 ** 0.5), ("10/4", 2.5), ("3,5*2", 7.0),
])
def test_calculadora(expr, valor):
    assert safe_eval_math(expr) == pytest.approx(valor)


@pytest.mark.parametrize("expr", ["__import__('os')", "open('x')", "", "a+1"])
def test_calculadora_rechaza(expr):
    with pytest.raises(Exception):
        safe_eval_math(expr)


def test_resultado_para_decir():
    assert tools.execute_tool("calculate", {"expression": "10/4"}) == "CALC_RESULT::Eso es igual a 2.5."
    assert tools.execute_tool("calculate", {"expression": "2*3.0"}) == "CALC_RESULT::Eso es igual a 6."


@pytest.mark.parametrize("frase, nombre", [
    ("qué hora es", "get_time"), ("oye bmo, dime la hora", "get_time"),
    ("cuánta batería queda", "battery_status"),
])
def test_atajos(frase, nombre):
    match = tools.match_shortcut(frase)
    assert match and match[0] == nombre


def test_abro_es_abre():
    assert _corregir_stt("Abro YouTube en el televisor") == "Abre YouTube en el televisor"
    assert _corregir_stt("abro youtube") == "abre youtube"
    assert tools.match_shortcut("Abro YouTube")[0] == "open_youtube"


def test_abro_en_medio_no_se_toca():
    assert _corregir_stt("cuando abro spotify recuérdame algo") == "cuando abro spotify recuérdame algo"


@pytest.mark.parametrize("label, esperado", [("diez minutos", None), ("10 minutos", None),
                                             ("media hora", None), ("la pasta", "la pasta")])
def test_etiqueta_util(label, esperado):
    assert _etiqueta_util(label) == esperado


@pytest.mark.parametrize("frase, expresion, resultado", [
    ("Calcula ochenta y dos mil más veinticinco mil", "82000+25000", "107000"),
    ("Calcula mil quinientos menos doscientos uno", "1500-201", "1299"),
    ("Calcula la raíz cuadra de cuatro", "sqrt(4)", "2"),
    ("¿Cuánto es la raíz cuadrada de ochenta y uno?", "sqrt(81)", "9"),
    ("Y cuál es la raíz cuadrada de ocho", "sqrt(8)", "2.8284"),
    ("Ocho al cuadrado cuanto es", "8**2", "64"),
    ("¿Cuánto es ocho al cuadrado?", "8**2", "64"),
    ("45x12", "45*12", "540"),
    ("Calcula cuarenta y cinco por doce", "45*12", "540"),
    ("¿Cuánto es veintidós más 8?", "22+8", "30"),
    ("Calcula 3,5 dividido entre dos", "3.5/2", "1.75"),
    ("Cuánto da cien menos treinta y nueve", "100-39", "61"),
])
def test_cuenta_hablada(frase, expresion, resultado):
    nombre, args = tools.match_shortcut(frase)
    assert (nombre, args) == ("calculate", {"expression": expresion})
    assert tools.execute_tool(nombre, args) == f"CALC_RESULT::Eso es igual a {resultado}."


@pytest.mark.parametrize("frase", ["calcula cinco por dos más tres", "no calcules cinco por dos",
                                    "calcula treinta por ciento de cien", "calcula cinco por",
                                    "calcula dos y tres por cuatro", "calcula dos dos por tres"])
def test_no_calcula_fragmentos(frase):
    from core.numeros_habla import expresion_hablada
    assert expresion_hablada(frase) is None
