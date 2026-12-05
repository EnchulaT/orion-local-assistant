"""Abrir cualquier aplicación por su nombre (accesos .desktop)."""
import pytest

import tools
from core.config import load_config
from tools.apps import buscar, indexar


def _desktop(carpeta, ident, **campos):
    lineas = ["[Desktop Entry]", "Type=Application"] + [f"{k.replace('_es', '[es]')}={v}" for k, v in campos.items()]
    (carpeta / f"{ident}.desktop").write_text("\n".join(lineas) + "\n")


@pytest.fixture
def apps(tmp_path):
    _desktop(tmp_path, "discord", Name="Discord")
    _desktop(tmp_path, "org.gnome.Calculator", Name="Calculator", Name_es="Calculadora", Keywords="math;")
    _desktop(tmp_path, "google-chrome", Name="Google Chrome", GenericName="Web Browser",
             GenericName_es="Navegador web")
    _desktop(tmp_path, "oculta", Name="Oculta", NoDisplay="true")
    return indexar([str(tmp_path)])


@pytest.mark.parametrize("pedido, ident", [
    ("discord", "discord"), ("calculadora", "org.gnome.Calculator"), ("chrome", "google-chrome"),
    ("navegador", "google-chrome"), ("discor", "discord"), ("oculta", None), ("photoshop", None),
])
def test_buscar(apps, pedido, ident):
    app = buscar(pedido, apps)
    assert (app[0] if app else None) == ident


@pytest.mark.parametrize("texto, tool", [
    ("abre discord", "abrir_app"), ("BMO, ábreme la calculadora, por favor", "abrir_app"),
    ("abre youtube", "open_youtube"), ("abre netflix en la tele", "tv_abrir_app"),
    ("Abre YouTube, por favor", "open_youtube"), ("Abres YouTube, por favor", "open_youtube"),
    ("¿cómo abro un archivo?", None),
])
def test_atajo(texto, tool):
    c = load_config()
    tools.load_user_tools(c)
    m = tools.match_shortcut(texto, c)
    assert (m[0] if m else None) == tool
