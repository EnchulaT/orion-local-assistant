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


def test_ir_a_espacio_ok_ya_activo_y_errores():
    estado = {"activo": 1}

    def leer(*a):
        mon = [{"name": "eDP-1", "focused": True, "activeWorkspace": {"id": estado["activo"]}}]
        return json.dumps({"workspaces": [{"id": i, "name": str(i), "monitor": "eDP-1", "windows": 0}
                                          for i in (1, 3)], "monitors": mon}[a[0]])

    def ir(*a):
        estado["activo"] = int(a[1])

    assert h.ir_a_espacio(3, leer, ir)[0] == "ok" and estado["activo"] == 3
    assert h.ir_a_espacio(3, leer, ir)[0] == "ya_activo"
    assert h.ir_a_espacio(0, leer, ir)[0] == "invalido"
    assert h.ir_a_espacio("x", leer, ir)[0] == "invalido"
    assert h.ir_a_espacio(99, leer, ir)[0] == "invalido"
    estado["activo"] = 3
    assert h.ir_a_espacio(1, leer, lambda *a: None)[0] == "fallo"
    assert h.ir_a_espacio(1, lambda *a: "", ir)[0] == "sin_hyprland"


def test_frase_ve_al_escritorio_tres():
    import tools
    r = tools.match_shortcut("Ve al escritorio tres")
    assert r and r[0] == "cambiar_escritorio" and r[1]["numero"] == "tres"
