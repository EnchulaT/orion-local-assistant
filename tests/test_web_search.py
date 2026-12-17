

def test_deep_research_sin_internet_no_toca_el_buscador(monkeypatch):
    """Auditoría 2026-12-17: la protección vive en la herramienta, no solo en la ruta de permisos."""
    from core import red
    from tools import web_search as ws

    llamadas = []

    class Falso:
        def __enter__(self):
            llamadas.append("abre")
            return self

        def __exit__(self, *a):
            return False

        def text(self, *a, **k):
            llamadas.append("texto")
            return []

    monkeypatch.setattr(ws, "DDGS", Falso)
    red.vincular({"internet": False})
    try:
        r = ws.handle_deep_research({"query": "perros"})
        with __import__("pytest").raises(red.SinInternet):
            ws._buscar("text", "perros", "wt-wt")
    finally:
        red.vincular({})
    assert r == "SAY::" + red.MENSAJE and llamadas == []
