import json
from pathlib import Path

import pytest

from benchmarks.evaluar_intenciones import evaluar
from core.comprension import CLASES, clasificar

RAIZ = Path(__file__).resolve().parent.parent


def test_f01_matriz_sobre_el_corpus_de_intenciones():
    r = evaluar()
    assert r["casos"] == 64 and set(r["por_clase"]) == set(CLASES)
    assert all(v["casos"] == 16 for v in r["por_clase"].values())
    assert r["exactitud"] >= 0.95, r["confusiones"]
    assert all(v["recall"] >= 0.9 and v["precision"] >= 0.9 for v in r["por_clase"].values())
    assert sum(c["limitrofe"] for c in json.loads((RAIZ / "benchmarks/corpus/intenciones.json").read_text())["casos"]) >= 8


def test_f01_confusiones_se_registran_sin_ejecutar_efectos():
    llamadas = []
    casos = [{"id": "X1", "texto": "pon música", "clase": "consulta", "limitrofe": True}]
    r = evaluar(casos, clasificador=lambda t: llamadas.append(t) or ("orden", "x"))
    assert r["confusiones"] == [{"id": "X1", "texto": "pon música", "esperada": "consulta",
                                 "predicha": "orden", "limitrofe": True}]
    assert r["matriz"]["consulta"]["orden"] == 1 and llamadas == ["pon música"]
    import tools.registry as reg                           # clasificar no despacha nada
    import core.comprension as c
    assert "execute_tool" not in open(c.__file__).read() and "register" not in open(c.__file__).read()


def test_f01_independiente_de_los_ejemplos_de_ajuste_textos_reales_de_herramientas():
    """Las órdenes reales del corpus de E04 casi nunca deben quedar como simple conversación."""
    casos = json.loads((RAIZ / "benchmarks/corpus/herramientas_ejecucion.json").read_text())["casos"]
    positivos = [c for c in casos if not c["abstencion"]]
    como_charla = [c["texto"] for c in positivos if clasificar(c["texto"])[0] == "conversacion"]
    assert len(como_charla) <= 5, como_charla


@pytest.mark.parametrize("texto, clase", [
    ("¿Sigue lloviendo?", "consulta"), ("¿Puedes abrir Spotify?", "orden"), ("¿Puedes decirme la hora?", "consulta"),
    ("Orión, apágame la tele", "orden"), ("Revisa el disco y me avisas", "encargo"), ("", "conversacion"),
    ("Ya lo hice", "orden"), ("gracias", "conversacion"),
])
def test_f01_limitrofes(texto, clase):
    assert clasificar(texto)[0] == clase


from core.comprension import ContextoIntencion, entidades_de, tema_de


def test_f02_y_manana_conserva_el_tema_y_cambia_solo_la_entidad():
    c = ContextoIntencion()
    a = c.interpretar("¿Va a llover hoy en Cali?")
    assert a["tema"] == "clima" and a["clase"] == "consulta" and a["entidades"] == {"cuando": "hoy", "lugar": "cali"}
    b = c.interpretar("¿Y mañana?")
    assert b["seguimiento"] and b["tema"] == "clima" and b["clase"] == "consulta"
    assert b["entidades"] == {"cuando": "manana", "lugar": "cali"}          # hereda el lugar
    d = c.interpretar("¿y el viernes?")
    assert d["tema"] == "clima" and d["entidades"]["cuando"] == "el viernes"


def test_f02_cambio_de_tema_no_hereda_nada():
    c = ContextoIntencion()
    c.interpretar("¿Qué tengo en la agenda mañana?")
    r = c.interpretar("Pon música de salsa")
    assert not r["seguimiento"] and r["tema"] == "musica" and r["clase"] == "orden" and r["entidades"] == {}
    r = c.interpretar("¿Y mañana?")                                          # ahora el tema vigente es música
    assert r["seguimiento"] and r["tema"] == "musica"


def test_f02_seguimiento_sin_contexto_no_inventa_tema():
    r = ContextoIntencion().interpretar("¿Y mañana?")
    assert not r["seguimiento"] and r["tema"] is None and r["entidades"] == {"cuando": "manana"}


def test_f02_el_contexto_caduca_y_el_reinicio_lo_vacia():
    t = [0.0]
    c = ContextoIntencion(ttl_s=60, reloj=lambda: t[0])
    c.interpretar("¿Cómo está el clima hoy?")
    t[0] = 59
    assert c.interpretar("¿Y mañana?")["seguimiento"]
    t[0] = 59 + 61
    assert not c.interpretar("¿Y el lunes?")["seguimiento"]                  # pasó el tiempo
    c.olvidar()
    assert c.actual is None
    assert ContextoIntencion().actual is None                                # reinicio = sesión nueva


def test_f02_temas_y_entidades():
    assert tema_de("¿Cuánta RAM me queda?") == "recursos" and tema_de("hola") is None
    assert entidades_de("el clima de pasado mañana en Medellín") == {"cuando": "pasado manana", "lugar": "medellin"}
