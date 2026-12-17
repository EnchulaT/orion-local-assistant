import json

import pytest

from benchmarks import seleccion_configuracion as sel

E27 = {"sola": {"chat": {"n": 11, "p50": 1.0, "perdidas": 0}, "trabajador": {"n": 3, "p50": 10.0, "perdidas": 0}},
       "junto": {"chat": {"n": 10, "p50": 4.0, "perdidas": 0}, "trabajador": {"n": 1, "p50": 70.0, "perdidas": 1}}}


def cand(nombre, funcion="conversacion", **cambios):
    base = {"nombre": nombre, "funcion": funcion, "calidad": 0.8, "exactitud": 0.8,
            "latencia_ms": 1000, "memoria_mib": 2000, "estabilidad": 1.0,
            "autorizado": True, "ejecucion_correcta": True}
    return {**base, **cambios}


def test_elige_el_primer_puesto_por_funcion():
    perfil, motivos = sel.seleccionar([cand("a"), cand("b", latencia_ms=3000),
                                       cand("t", "herramientas")])
    assert perfil == {"conversacion": "a", "herramientas": "t"}
    assert "puntos" in motivos["conversacion"]


def test_sin_validos_conserva_el_previo():
    perfil, motivos = sel.seleccionar([cand("a", autorizado=False)], {"conversacion": "viejo"})
    assert perfil == {"conversacion": "viejo"}
    assert "conserva viejo" in motivos["conversacion"] and "autorización" in motivos["conversacion"]


def test_competencia_escala_latencia_y_estabilidad():
    [c, t] = sel.bajo_competencia([cand("a"), cand("t", "herramientas")], E27)
    assert c["latencia_ms"] == pytest.approx(4000) and c["estabilidad"] == 1.0
    assert t["latencia_ms"] == pytest.approx(7000) and t["estabilidad"] == pytest.approx(0.5)


def test_con_orion_activo_la_inestabilidad_descarta_y_se_conserva_el_previo():
    perfil, _ = sel.seleccionar([cand("t", "herramientas")], {"herramientas": "previo"}, E27)
    assert perfil == {"herramientas": "previo"}


def test_aplicar_escribe_y_conserva_si_verifica(tmp_path):
    ruta = tmp_path / "perfil.json"
    assert sel.aplicar({"conversacion": "a"}, ruta, lambda p: True)
    assert json.loads(ruta.read_text()) == {"conversacion": "a"}


@pytest.mark.parametrize("fallo", [lambda p: False, lambda p: 1 / 0])
def test_fallo_devuelve_el_perfil_previo(tmp_path, fallo):
    ruta = tmp_path / "perfil.json"
    ruta.write_text('{"conversacion": "viejo"}')
    assert not sel.aplicar({"conversacion": "nuevo"}, ruta, fallo)
    assert json.loads(ruta.read_text()) == {"conversacion": "viejo"}


def test_fallo_sin_perfil_previo_no_deja_archivo(tmp_path):
    ruta = tmp_path / "perfil.json"
    assert not sel.aplicar({"conversacion": "nuevo"}, ruta, lambda p: False)
    assert not ruta.exists() and sel.leer_perfil(ruta) == {}
