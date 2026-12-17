import ast
import subprocess
from pathlib import Path

import pytest

from core import captura as cap

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 10


class Falso:
    def __init__(self, salida=PNG, codigo=0):
        self.llamadas, self.salida, self.codigo = [], salida, codigo

    def __call__(self, cmd, **kw):
        self.llamadas.append(cmd)
        return subprocess.CompletedProcess(cmd, self.codigo, self.salida, b"")


def test_j14_permiso_denegado_no_ejecuta_nada():
    f = Falso()
    with pytest.raises(cap.CapturaNoPermitida):
        cap.capturar({}, f)
    with pytest.raises(cap.CapturaNoPermitida):
        cap.capturar({"captura_permitida": False}, f)
    assert f.llamadas == []


def test_j14_captura_puntual_en_memoria_una_sola_vez_y_sin_archivos():
    f = Falso()
    assert cap.capturar({"captura_permitida": True}, f, which=lambda n: "/usr/bin/grim") == PNG
    assert f.llamadas == [["grim", "-t", "png", "-"]]                    # «-» = salida estándar, no hay archivo


def test_j14_fallos_se_informan_sin_inventar_imagen():
    cfg = {"captura_permitida": True}
    with pytest.raises(cap.CapturaFallo, match="no está instalado"):
        cap.capturar(cfg, Falso(), which=lambda n: None)
    with pytest.raises(cap.CapturaFallo, match="imagen"):
        cap.capturar(cfg, Falso(salida=b"basura"), which=lambda n: "/x")
    with pytest.raises(cap.CapturaFallo):
        cap.capturar(cfg, Falso(codigo=1), which=lambda n: "/x")

    def tarda(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 10)
    with pytest.raises(cap.CapturaFallo, match="Timeout"):
        cap.capturar(cfg, tarda, which=lambda n: "/x")


def test_j14_rutas_presentes_se_comprueban_en_vez_de_suponerse():
    r = cap.rutas_presentes(which=lambda n: "/x" if n == "grim" else None, entorno={"WAYLAND_DISPLAY": "wayland-1"})
    assert (r["grim"], r["tesseract"], r["wayland"]) == (True, False, True)
    assert cap.rutas_presentes(which=lambda n: None, entorno={})["wayland"] is False


def test_j14_no_hay_almacenamiento_continuo_ni_bucles_en_el_modulo():
    arbol = ast.parse(Path(cap.__file__).read_text())
    assert not [n for n in ast.walk(arbol) if isinstance(n, (ast.While, ast.For))]
    fuente = Path(cap.__file__).read_text()
    assert "open(" not in fuente and "write_bytes" not in fuente and "tempfile" not in fuente and "Thread" not in fuente
