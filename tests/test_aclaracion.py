import json
from pathlib import Path

import pytest

import tools
from core.aclaracion import decidir

RAIZ = Path(__file__).resolve().parent.parent
ESPERADO = {"cita": "abstener", "negacion": "abstener", "permiso_denegado": "abstener", "ambiguedad": "aclarar"}


@pytest.fixture(scope="module", autouse=True)
def herramientas():
    tools.load_user_tools()


def _negativos():
    return json.loads((RAIZ / "benchmarks/corpus/herramientas_negativas.json").read_text())["casos"]


def test_f14_los_24_casos_negativos_no_ejecutan_y_se_resuelven_como_corresponde():
    casos = _negativos()
    assert len(casos) == 24
    for c in casos:
        d = decidir(c["texto"])
        assert d.accion == ESPERADO[c["categoria"]], (c["texto"], d.accion, d.motivo)
        assert d.plan is None                                       # sin plan = sin efectos posibles


def test_f14_las_aclaraciones_traen_una_pregunta():
    for texto in ("Pon eso", "Cámbialo", "¿Lo abro?", "Ponme un temporizador", "Recuérdame", "Mándale un mensaje"):
        d = decidir(texto)
        assert d.accion == "aclarar" and d.pregunta.endswith("?"), (texto, d)


def test_f14_con_referente_el_pronombre_ya_no_pide_aclarar():
    assert decidir("Pon eso", hay_referente=False).motivo == "pronombre sin referente"
    d = decidir("Pon eso", hay_referente=True)                    # el referente existe, pero sin resolverlo no se adivina
    assert d.motivo != "pronombre sin referente" and d.accion != "ejecutar"


def test_f14_ordenes_claras_se_ejecutan_con_plan_y_las_consultas_solo_responden():
    d = decidir("Abre Spotify y luego dime la hora")
    assert d.accion == "ejecutar" and [p.herramienta for p in d.plan.pasos] == ["abrir_spotify", "get_time"]
    assert decidir("¿Qué hora es?").accion in ("responder", "ejecutar")
    assert decidir("Hola, ¿cómo estás?").accion == "responder"
    assert decidir("Estoy cansado").accion == "responder"


def test_f14_parte_ininteligible_de_una_orden_se_pregunta_sin_ejecutar_nada():
    d = decidir("Abre Spotify y luego glorbo zanzibar")
    assert d.accion == "aclarar" and "glorbo zanzibar" in d.pregunta


def test_f14_orden_positiva_junto_a_otra_negada_ejecuta_solo_la_positiva():
    d = decidir("Abre Spotify pero no apagues la tele")
    assert d.accion == "ejecutar" and [p.herramienta for p in d.plan.pasos] == ["abrir_spotify"]


def test_f14_regresion_completa_de_f_con_el_ejemplo_de_la_guia():
    """Frase → decisión → plan → ejecución con dobles → resumen; las cuatro peticiones y el diagnóstico local."""
    from benchmarks.corpus_herramientas import esquemas_registro
    from core.planes import ejecutar_plan, resumir
    frase = "Abre Spotify y YouTube, luego dime la hora y averigua qué programas están gastando más memoria"
    d = decidir(frase)
    assert d.accion == "ejecutar" and len(d.plan.pasos) == 4
    espia = []
    inf = ejecutar_plan(d.plan, lambda n, a: espia.append(n) or "SAY::ok", esquemas_registro(), tools.registry.nombre_canonico)
    assert espia == ["abrir_spotify", "open_youtube", "get_time", "encargar"] and inf.completo
    assert d.plan.pasos[3].args["tarea"].lower().startswith("averigua")        # el diagnóstico sigue siendo un encargo local
    assert resumir(d.plan, inf).texto == "Listo, hice todo lo que pediste."
