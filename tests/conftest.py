"""Configuración común de pytest: añade la raíz del repo a sys.path."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _fallos_en_temporal(tmp_path, monkeypatch):
    """J19: ninguna prueba escribe `fallos.db` en la raíz del repo; cada una lleva el suyo."""
    from core import fallos
    monkeypatch.setattr(fallos, "ARCHIVO", str(tmp_path / "fallos_prueba.db"))
    from core import preferencias
    monkeypatch.setattr(preferencias, "ARCHIVO", str(tmp_path / "preferencias_prueba.db"))
