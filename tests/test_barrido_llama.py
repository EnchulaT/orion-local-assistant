from pathlib import Path

from benchmarks import barrido_llama as b


def test_e19_topologia_lee_rangos_de_nucleos(monkeypatch):
    datos = {"cpu_core": "0-3,8", "cpu_atom": "4-7"}
    monkeypatch.setattr(Path, "read_text", lambda self: datos[self.parent.name])
    assert b.topologia() == ({0, 1, 2, 3, 8}, {4, 5, 6, 7})


def test_e19_cpu_no_hibrida_devuelve_conjuntos_vacios(monkeypatch):
    def falla(self):
        raise OSError
    monkeypatch.setattr(Path, "read_text", falla)
    assert b.topologia() == (set(), set())


def test_e18_la_tabla_lista_cada_punto():
    t = b.tabla("T", "hilos", [(4, {"ttft_s": 0.5, "tok_s": 20, "rss_gb": 0.2, "arranque_s": 1})])
    assert "| 4 | 0.5 | 20 | 0.2 | 1 |" in t
