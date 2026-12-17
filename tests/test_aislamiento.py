import os
from pathlib import Path

import pytest

from core.aislamiento import probar


@pytest.fixture
def herramienta(tmp_path):
    def crear(codigo):
        f = tmp_path / "h.py"
        f.write_text(codigo)
        return f
    return crear


def test_j20_herramienta_sana_devuelve_resultados_sinteticos(herramienta):
    f = herramienta("def suma(a, b):\n    return a + b\n")
    inf = probar(f, [{"funcion": "suma", "args": {"a": 2, "b": 3}}])
    assert inf.todo_ok and inf.resultados == [{"ok": True, "valor": "5"}]


def test_j20_un_error_queda_en_el_informe_y_las_demas_entradas_siguen(herramienta):
    f = herramienta("def rota():\n    raise ValueError('mal')\ndef bien():\n    return 'ok'\n")
    inf = probar(f, [{"funcion": "rota"}, {"funcion": "bien"}, {"funcion": "no_existe"}])
    assert [r["ok"] for r in inf.resultados] == [False, True, False]
    assert inf.resultados[0]["error"].startswith("ValueError") and not inf.todo_ok


def test_j20_bucle_infinito_se_corta_por_tiempo_sin_colgar_al_llamante(herramienta):
    f = herramienta("def girar():\n    while True:\n        pass\n")
    inf = probar(f, [{"funcion": "girar"}], cpu_s=60, tiempo_s=2)
    assert inf.abortado == "tiempo" and not inf.todo_ok


def test_j20_limite_de_cpu_mata_el_hijo(herramienta):
    f = herramienta("def girar():\n    while True:\n        pass\n")
    inf = probar(f, [{"funcion": "girar"}], cpu_s=1, tiempo_s=20)
    assert inf.abortado == "proceso"


def test_j20_exceso_de_memoria_es_un_error_controlado(herramienta):
    f = herramienta("def gastar():\n    return len(bytearray(2 * 1024**3))\n")
    inf = probar(f, [{"funcion": "gastar"}], memoria_mb=400)
    assert not inf.todo_ok and (inf.abortado or "Memory" in inf.resultados[0]["error"])


def test_j20_sin_efectos_reales_red_procesos_borrado_y_escritura_fuera(herramienta, tmp_path):
    objetivo = tmp_path / "no_tocar.txt"
    objetivo.write_text("intacto")
    fuera = tmp_path / "fuera.txt"
    f = herramienta(f"""
import os, socket, subprocess
def red():
    socket.create_connection(("93.184.216.34", 80), 1)
def conectar():
    socket.socket().connect(("127.0.0.1", 9))
def proceso():
    subprocess.run(["touch", {str(fuera)!r}])
def comando():
    os.system("touch {fuera}")
def borrar():
    os.remove({str(objetivo)!r})
def escribir():
    open({str(fuera)!r}, "w").write("x")
def escribir_dentro():
    open("propio.txt", "w").write("x"); return "ok"
""")
    nombres = ["red", "conectar", "proceso", "comando", "borrar", "escribir"]
    inf = probar(f, [{"funcion": n} for n in nombres] + [{"funcion": "escribir_dentro"}])
    assert [r["ok"] for r in inf.resultados] == [False] * 6 + [True]
    assert all("bloqueado" in r["error"] or "bloqueada" in r["error"] or "fuera" in r["error"] for r in inf.resultados[:6])
    assert objetivo.read_text() == "intacto" and not fuera.exists()


def test_j20_el_directorio_temporal_se_borra_y_el_import_roto_se_informa(herramienta):
    antes = {p for p in os.listdir("/tmp") if p.startswith("orion-aislado-")}
    inf = probar(herramienta("raise RuntimeError('no importa')\n"), [{"funcion": "x"}])
    assert not inf.todo_ok and "import" in inf.resultados[0]["error"]
    assert {p for p in os.listdir("/tmp") if p.startswith("orion-aislado-")} == antes


# ---- R01: el aislamiento lo da el sistema operativo, también durante el import ----

def test_r01_el_import_malicioso_no_ve_secretos_ni_escribe_fuera(herramienta, tmp_path):
    secreto = tmp_path / "secreto.txt"
    secreto.write_text("TOKEN")
    marca = tmp_path / "marca_import.txt"
    f = herramienta(f"""
import os
try:
    open({str(marca)!r}, "w").write("x")          # escritura en el import
except BaseException:
    pass
VISTO = os.path.exists({str(secreto)!r}) or os.path.exists(os.path.expanduser("~/.ssh"))
def visto():
    return VISTO
def lee():
    return open({str(secreto)!r}).read()
""")
    inf = probar(f, [{"funcion": "visto"}, {"funcion": "lee"}])
    assert inf.aislado and inf.resultados[0] == {"ok": True, "valor": "False"}
    assert not inf.resultados[1]["ok"] and "TOKEN" not in str(inf.resultados)
    assert not marca.exists()


def test_r01_el_import_no_tiene_red_aunque_se_salte_los_parches_de_python(herramienta):
    f = herramienta("""
import ctypes, socket
s = ctypes.CDLL(None).socket(2, 1, 0)
def red():
    c = ctypes.CDLL(None)
    # connect(127.0.0.1:9) crudo, sin pasar por socket.connect parcheado
    import struct
    dir_ = struct.pack("<HH4s8x", 2, 0x0900, bytes([127, 0, 0, 1]))
    return c.connect(c.socket(2, 1, 0), dir_, 16)
def procesos():
    import ctypes
    return ctypes.CDLL(None).system(b"touch /work/x")
""")
    inf = probar(f, [{"funcion": "red"}, {"funcion": "procesos"}])
    assert inf.aislado
    assert inf.resultados[0]["valor"] == "-1"               # connect crudo falla: no hay red en el espacio de nombres


def test_r01_sin_bubblewrap_no_se_ejecuta_nada(herramienta, tmp_path, monkeypatch):
    from core import aislamiento
    marca = tmp_path / "se_ejecuto.txt"
    f = herramienta(f"open({str(marca)!r}, 'w').write('x')\ndef a():\n    return 1\n")
    monkeypatch.setitem(aislamiento._BWRAP, "ok", False)
    inf = probar(f, [{"funcion": "a"}])
    assert inf.abortado == "sin_aislamiento" and not inf.todo_ok and not inf.aislado and not marca.exists()


def test_r01_salida_excesiva_no_rompe_ni_se_cuela(herramienta):
    f = herramienta("import sys\ndef ruido():\n    print('x' * 10_000_000)\n    sys.stderr.write('y' * 10_000_000)\n    return 'fin'\n")
    inf = probar(f, [{"funcion": "ruido"}])
    assert inf.todo_ok and inf.resultados == [{"ok": True, "valor": "'fin'"}]


def test_r01_valor_enorme_se_recorta(herramienta):
    inf = probar(herramienta("def g():\n    return 'a' * 5_000_000\n"), [{"funcion": "g"}])
    assert inf.todo_ok and len(inf.resultados[0]["valor"]) <= 502


def test_r01_el_informe_lleva_la_huella_del_codigo_probado(herramienta):
    from core.aislamiento import huella_texto
    codigo = "def a():\n    return 1\n"
    inf = probar(herramienta(codigo), [{"funcion": "a"}])
    assert inf.huella == huella_texto(codigo)


def test_r01_limpia_el_directorio_de_preparacion_tambien_si_hay_tiempo_agotado(herramienta):
    antes = {p for p in os.listdir("/tmp") if p.startswith("orion-aislado-")}
    probar(herramienta("def g():\n    while True:\n        pass\n"), [{"funcion": "g"}], cpu_s=60, tiempo_s=1)
    assert {p for p in os.listdir("/tmp") if p.startswith("orion-aislado-")} == antes


def test_r01_uso_legitimo_importa_el_proyecto_y_usa_su_directorio_de_trabajo(herramienta):
    f = herramienta("""
from tools.decorator import tool
import json
def util():
    open('/work/a.json', 'w').write(json.dumps({'k': 1}))
    return json.load(open('/work/a.json'))
""")
    inf = probar(f, [{"funcion": "util"}])
    assert inf.todo_ok and inf.resultados[0]["valor"] == "{'k': 1}"
