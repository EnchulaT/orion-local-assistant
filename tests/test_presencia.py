"""Presencia: el mouse o la ventana activa cambian = estás; pantalla completa = estás."""
import json

from core.presencia import Presencia


def test_presencia():
    t = [0.0]
    estado = {"cursor": "10, 10", "ventana": {"class": "kitty", "title": "a", "fullscreen": False}}
    leer = lambda *a: estado["cursor"] if a[0] == "cursorpos" else json.dumps(estado["ventana"])  # noqa: E731
    p = Presencia(ausente_tras_s=300, reloj=lambda: t[0], leer=leer)
    p.actualizar()
    t[0] = 400
    p.actualizar()
    assert not p.presente()                      # 400 s sin cambios
    estado["cursor"] = "20, 30"
    p.actualizar()
    assert p.presente() and p.ventana == ("kitty", "a")
    t[0] = 800
    estado["ventana"] = {"class": "mpv", "title": "peli", "fullscreen": True}
    p.actualizar()
    t[0] = 2000
    p.actualizar()
    assert p.presente()                          # viendo algo a pantalla completa
