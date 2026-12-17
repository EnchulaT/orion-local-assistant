import json

from core import hyprland as h

WS = [{"id": 2, "name": "2", "monitor": "HDMI-A-1", "windows": 1},
      {"id": 1, "name": "1", "monitor": "eDP-1", "windows": 3},
      {"id": 3, "name": "3", "monitor": "eDP-1", "windows": 0}]
MON = [{"name": "eDP-1", "focused": True, "activeWorkspace": {"id": 1}},
       {"name": "HDMI-A-1", "focused": False, "activeWorkspace": {"id": 2}}]


def leer_de(ws=WS, mon=MON):
    def leer(*a):
        return json.dumps({"workspaces": ws, "monitors": mon}[a[0]])
    return leer


def test_varios_monitores_marca_enfocado_y_visibles():
    e = h.estado_espacios(leer_de())
    assert e.disponible and e.activo == 1
    assert [x.id for x in e.espacios] == [1, 2, 3]
    assert e.por_id(1).enfocado and e.por_id(1).activo
    assert e.por_id(2).activo and not e.por_id(2).enfocado
    assert not e.por_id(3).activo and e.por_id(1).ventanas == 3


def test_sesion_ausente_o_respuesta_rota():
    assert not h.estado_espacios(lambda *a: "").disponible
    assert not h.estado_espacios(lambda *a: "no es json").disponible
    assert not h.estado_espacios(lambda *a: '{"x":1}').disponible


def test_sin_monitores_no_hay_enfocado_pero_lista():
    e = h.estado_espacios(leer_de(mon=[]))
    assert e.disponible and e.activo is None and len(e.espacios) == 3


def test_entradas_invalidas_se_ignoran():
    e = h.estado_espacios(leer_de(ws=[{"name": "x"}, "hola", WS[1]]))
    assert [x.id for x in e.espacios] == [1]
