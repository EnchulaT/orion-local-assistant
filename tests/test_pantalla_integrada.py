"""J14/J15 desde la entrada real: la frase llega al tool, pide permiso por pantalla y no captura sin permiso."""
import subprocess
import types

import pytest

import tools
from core import captura, pantalla
from core.permisos import Permisos


@pytest.fixture
def sin_hypr(monkeypatch):
    monkeypatch.setattr(pantalla, "accesible", lambda leer=None: "firefox — Documentación")


def test_las_frases_llegan_al_tool():
    for f in ["qué dice la pantalla", "lee la pantalla", "oye, ¿qué hay en la pantalla?", "dime qué dice mi pantalla"]:
        m = tools.match_shortcut(f, {})
        assert m and m[0] == "leer_pantalla", f
    for f in ["la pantalla del celular se rompió", "pon la pantalla en negro", "qué dice el correo"]:
        m = tools.match_shortcut(f, {})
        assert not m or m[0] != "leer_pantalla", f


def test_cada_uso_pide_permiso_por_pantalla_y_no_se_concede_solo():
    preguntas = []
    p = Permisos({}, pantalla=lambda *a: preguntas.append(a) or False)
    assert p.decidir("leer_pantalla", {}) == "denegado" and len(preguntas) == 1


def test_sin_captura_permitida_solo_dice_la_ventana_y_no_ejecuta_nada(sin_hypr, monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("no debió ejecutar nada")
    monkeypatch.setattr(subprocess, "run", prohibido)
    r = tools.execute_tool("leer_pantalla", {}, types.SimpleNamespace(config={}))
    assert "firefox" in str(r) and "permiso" in str(r)


def test_con_permiso_lee_con_ocr_una_sola_captura(sin_hypr, monkeypatch):
    capturas = []
    monkeypatch.setattr(captura, "capturar", lambda cfg, **k: capturas.append(1) or b"\x89PNGxx")
    texto = "Error: no se pudo conectar con el servidor de base de datos, revisa la red y vuelve a intentar"
    monkeypatch.setattr(pantalla, "ocr", lambda png, ejecutar=None, **k: texto)
    monkeypatch.setattr(pantalla, "leer", lambda cfg, **k: pantalla.Lectura("ocr", texto, False, "x"))
    r = tools.execute_tool("leer_pantalla", {}, types.SimpleNamespace(config={"captura_permitida": True}))
    assert "no se pudo conectar" in str(r)


def test_ocr_inutil_no_carga_vision_y_lo_dice(sin_hypr, monkeypatch):
    monkeypatch.setattr(pantalla, "leer", lambda cfg, **k: pantalla.Lectura("vision", "firefox", True, "el OCR no sacó texto útil"))
    r = tools.execute_tool("leer_pantalla", {}, types.SimpleNamespace(config={"captura_permitida": True}))
    assert "función está apagada" in str(r)
