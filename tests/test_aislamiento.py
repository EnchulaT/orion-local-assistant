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
