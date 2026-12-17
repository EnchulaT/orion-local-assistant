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


from core.comprension import resolver_referencia as rr

LISTA = ["Alicia en el país", "Bohemian Rhapsody", "Cumbia sampuesana"]


@pytest.mark.parametrize("texto, i", [
    ("el segundo", 1), ("Pon el primero", 0), ("la tercera", 2), ("el último", 2), ("el penúltimo", 1),
    ("el número 2", 1), ("la 3", 2), ("el tercero por favor", 2),
])
def test_f03_ordinales_y_numeros(texto, i):
    r = rr(texto, LISTA)
    assert r.estado == "ok" and r.indice == i and r.elemento == LISTA[i]


def test_f03_indice_invalido_pregunta_en_vez_de_adivinar():
    r = rr("el quinto", LISTA)
    assert r.estado == "indice_invalido" and "Solo tengo 3" in r.pregunta and r.elemento is None
    assert rr("el número 0", LISTA).estado == "indice_invalido" and rr("la 12", LISTA).estado == "indice_invalido"
    assert rr("el segundo", []).estado == "sin_lista"
    assert rr("el penúltimo", ["a"]).estado == "indice_invalido"


def test_f03_ese_con_foco_o_dos_referentes_plausibles():
    assert rr("ese", LISTA, foco=1).elemento == "Bohemian Rhapsody"
    r = rr("ese", LISTA)                                         # tres candidatos y nada que oriente
    assert r.estado == "ambigua" and "3" in r.pregunta
    assert rr("esa", ["única"]).elemento == "única" and rr("eso", []).estado == "sin_lista"


def test_f03_lo_anterior_el_siguiente_y_el_otro():
    assert rr("lo anterior", LISTA, foco=2).elemento == "Bohemian Rhapsody"
    assert rr("el siguiente", LISTA, foco=0).elemento == "Bohemian Rhapsody"
    assert rr("el siguiente", LISTA, foco=2).estado == "indice_invalido"
    assert rr("lo anterior", LISTA).estado == "sin_referencia"
    assert rr("el otro", LISTA[:2], foco=0).elemento == "Bohemian Rhapsody"
    assert rr("el otro", LISTA, foco=0).estado == "ambigua"


def test_f03_sin_referencia_no_inventa():
    r = rr("pon salsa", LISTA, foco=1)
    assert r.estado == "sin_referencia" and r.elemento is None


from core.comprension import corregir


def test_f04_el_martes_perdon_el_jueves_cambia_solo_el_dia():
    r = corregir("Recuérdame el martes a las tres, perdón, el jueves, llamar al médico")
    assert r.cambios == [("dia", "el martes", "el jueves")] and not r.sin_resolver
    assert r.texto == "Recuérdame el jueves a las tres llamar al médico"


def test_f04_dos_correcciones_en_una_frase_y_se_conservan_los_demas_campos():
    r = corregir("Ponme una alarma mañana a las seis, digo, el viernes, no, mejor a las siete")
    assert r.cambios == [("dia", "mañana", "el viernes"), ("hora", "a las seis", "a las siete")]
    assert r.texto == "Ponme una alarma el viernes a las siete"


def test_f04_temporizador_y_cantidad():
    r = corregir("Ponme un temporizador de 5 minutos, perdón, de 10 minutos")
    assert r.cambios == [("cantidad", "5 minutos", "10 minutos")] and r.texto == "Ponme un temporizador de 10 minutos"


def test_f04_sin_marcador_no_toca_nada():
    t = "Recuérdame el martes a las tres llamar al médico"
    r = corregir(t)
    assert r.texto == t and r.cambios == [] and r.sin_resolver == []


def test_f04_correccion_de_un_dato_ausente_no_se_aplica_a_ciegas():
    r = corregir("Pon música, perdón, el jueves")
    assert r.cambios == [] and r.sin_resolver == ["el jueves"] and r.texto.startswith("Pon música")


def test_f04_correccion_ambigua_se_reporta_sin_adivinar():
    r = corregir("Abre Spotify, mejor Discord")
    assert r.cambios == [] and r.sin_resolver == ["Discord"] and r.texto == "Abre Spotify"


from core.comprension import acciones_permitidas, ejecutar_seguro, polaridad


def test_f05_orden_positiva_junto_a_una_negada_con_espias():
    espia = []
    res, bloq = ejecutar_seguro("Abre Spotify pero no apagues la tele", espia.append)
    assert espia == ["abre spotify"] and len(res) == 1
    assert bloq and bloq[0][1] == "negada" and "apagues la tele" in bloq[0][0]


@pytest.mark.parametrize("texto", [
    "No apagues la tele", "Nunca abras Discord", "Mejor no cierres Spotify", "Ya no quiero que enciendas la luz y no la prendas",
    "Dijo que apagues la tele", "Si te digo «apaga la tele» ¿qué haces?", "La frase \"abre Spotify\" es una orden",
    "Por ejemplo, borra todo", "No sé si debería abrir Discord", "Cuando te diga pausa, pausas",
])
def test_f05_mencionadas_o_negadas_no_ejecutan_nada(texto):
    espia = []
    ejecutar_seguro(texto, espia.append)
    assert espia == [], texto


@pytest.mark.parametrize("texto, esperadas", [
    ("Abre Spotify y no apagues la tele", ["abre spotify"]),
    ("No, mejor pon salsa", ["pon salsa"]),                       # «no,» corrige; no niega la orden que sigue
    ("Pon música, sube el volumen y luego apaga la tele", ["pon musica", "sube el volumen", "apaga la tele"]),
    ("Cierra Discord, pero no cierres Spotify", ["cierra discord"]),
    ("Oye Orión, abre YouTube", ["abre youtube"]),
])
def test_f05_ordenes_afirmadas(texto, esperadas):
    assert acciones_permitidas(texto)[0] == esperadas


def test_f05_polaridad_basica():
    assert polaridad("no abras nada") == "negada" and polaridad("abre spotify") == "afirmada"
    assert polaridad("dijo que apagues") == "mencion" and polaridad("tampoco apagues la luz") == "negada"
