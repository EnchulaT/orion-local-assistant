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


CLIENTES = [
    {"address": "0xa", "class": "spotify", "title": "Spotify Premium", "workspace": {"id": 2}, "pid": 10, "mapped": True},
    {"address": "0xb", "class": "google-chrome", "title": "Spotify – Web Player", "workspace": {"id": 1}, "mapped": True},
    {"address": "0xc", "class": "google-chrome", "title": "Gmail", "workspace": {"id": 3}, "mapped": True},
    {"address": "0xd", "class": "org.gnome.Calculator", "title": "Calculadora", "workspace": {"id": 1}, "mapped": False},
    {"address": "0xe", "class": "discord", "title": "x", "workspace": {"id": 4}, "mapped": True},
]


def leer_clientes(activa="0xc"):
    return lambda *a: json.dumps({"clients": CLIENTES, "activewindow": {"address": activa}}[a[0]])


def test_ventanas_ignora_no_mapeadas_y_marca_enfocada():
    v = h.ventanas(leer_clientes())
    assert [x.direccion for x in v] == ["0xa", "0xb", "0xc", "0xe"]
    assert [x.direccion for x in v if x.enfocada] == ["0xc"]
    assert h.ventanas(lambda *a: "") == []


def test_se_identifica_por_clase_aunque_cambie_el_titulo_y_hay_varias_instancias():
    v = h.ventanas(leer_clientes())
    r = h.buscar_ventanas({"google-chrome", "Google Chrome"}, v)
    assert [x.direccion for x in r] == ["0xc", "0xb"]          # enfocada primero
    # «spotify» coincide por clase con la app, no con la pestaña de Chrome que lo nombra
    assert [x.direccion for x in h.buscar_ventanas({"spotify"}, v)] == ["0xa"]
    # ids de .desktop con prefijo: org.gnome.Calculator ↔ «calculator»
    assert h.buscar_ventanas({"org.gnome.Calculator"}, v) == []      # no mapeada
    assert [x.direccion for x in h.buscar_ventanas({"discord"}, v)] == ["0xe"]


def test_titulo_solo_si_ninguna_clase_coincide():
    v = h.ventanas(leer_clientes())
    assert [x.direccion for x in h.buscar_ventanas({"gmail"}, v)] == ["0xc"]
    assert h.buscar_ventanas({"zoom"}, v) == []


def test_abrir_app_no_duplica(monkeypatch):
    import tools.apps as apps
    monkeypatch.setattr(apps, "_apps", lambda: [("spotify", "Spotify", {"spotify"}, set())])
    reales = h.ventanas(leer_clientes())
    monkeypatch.setattr(apps.hyprland, "ventanas", lambda *a: reales)
    lanzado = []
    monkeypatch.setattr(apps.subprocess, "Popen", lambda *a, **k: lanzado.append(a))
    r = apps.handle_abrir_app({"app": "spotify"})
    assert "ya está abierta" in r and "escritorio 2" in r and not lanzado


class Mundo:
    """Hyprland simulado: ventanas con espacio y foco que reaccionan a `despachar`."""
    def __init__(self):
        self.v = {"0xa": {"address": "0xa", "class": "spotify", "title": "S", "workspace": {"id": 2}, "mapped": True},
                  "0xc": {"address": "0xc", "class": "google-chrome", "title": "G", "workspace": {"id": 1}, "mapped": True}}
        self.foco = "0xc"

    def leer(self, *a):
        if a[0] == "clients":
            return json.dumps(list(self.v.values()))
        return json.dumps({"address": self.foco})

    def despachar(self, *a):
        if a[0] == "focuswindow" and a[1][8:] in self.v:
            self.foco = a[1][8:]
        if a[0] == "movetoworkspacesilent":
            n, dire = a[1].split(",address:")
            if dire in self.v:
                self.v[dire]["workspace"] = {"id": int(n)}


def test_enfocar_ok_ya_activa_y_cierre_concurrente():
    m = Mundo()
    assert h.enfocar("0xa", m.leer, m.despachar)[0] == "ok" and m.foco == "0xa"
    assert h.enfocar("0xa", m.leer, m.despachar)[0] == "ya_activa"
    assert h.enfocar("0xzz", m.leer, m.despachar)[0] == "cerrada"
    assert h.enfocar("0xc", m.leer, lambda *a: m.v.pop("0xc"))[0] == "cerrada"      # se cierra durante la acción
    m2 = Mundo()
    assert h.enfocar("0xa", m2.leer, lambda *a: None)[0] == "fallo"


def test_mover_ventana_y_verifica():
    m = Mundo()
    assert h.mover("0xa", 4, m.leer, m.despachar)[0] == "ok" and m.v["0xa"]["workspace"]["id"] == 4
    assert h.mover("0xa", 4, m.leer, m.despachar)[0] == "ya_activa"
    assert h.mover("0xa", 0, m.leer, m.despachar)[0] == "invalido"
    assert h.mover("0xq", 2, m.leer, m.despachar)[0] == "cerrada"
    assert h.mover("0xa", 5, m.leer, lambda *a: None)[0] == "fallo"
    assert h.mover("0xa", 6, m.leer, lambda *a: m.v.pop("0xa"))[0] == "cerrada"


def test_frases_enfocar_y_mover():
    import tools
    r = tools.match_shortcut("Mueve spotify al escritorio cuatro")
    assert r[0] == "mover_app" and r[1] == {"app": "spotify", "escritorio": "cuatro"}
    r = tools.match_shortcut("enfoca discord")
    assert r[0] == "enfocar_app" and r[1]["app"] == "discord"
