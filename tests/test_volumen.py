import tools
from core import volumen as v


class Pw:
    """wpctl simulado con dos salidas; `cambiar_salida` imita pasar de parlantes a auriculares."""
    def __init__(self):
        self.salidas = {"parlantes": [0.70, False], "auriculares": [0.30, False]}
        self.activa = "parlantes"
        self.llamadas = []

    def cambiar_salida(self):
        self.activa = "auriculares"

    def __call__(self, *a):
        self.llamadas.append(a)
        s = self.salidas[self.activa]
        if a[0] == "get-volume":
            return f"Volume: {s[0]:.2f}" + (" [MUTED]" if s[1] else "") + "\n"
        if a[0] == "set-volume":
            s[0] = float(a[2])
        if a[0] == "set-mute":
            s[1] = a[2] == "1"
        return ""


def test_poner_lee_antes_y_despues():
    pw = Pw()
    estado, antes, despues, texto = v.poner(40, pw)
    assert estado == "ok" and antes.porcentaje == 70 and despues.porcentaje == 40 and "40%" in texto


def test_limites_se_recortan_y_se_dicen():
    pw = Pw()
    assert v.poner(150, pw)[0] == "limitado" and pw.salidas["parlantes"][0] == 1.0
    assert "máximo" in v.poner(150, pw)[3]
    assert v.poner(-5, pw)[0] == "limitado" and pw.salidas["parlantes"][0] == 0.0
    assert v.poner("x", pw)[0] == "fallo"


def test_silencio_se_activa_y_poner_volumen_lo_quita():
    pw = Pw()
    assert v.silenciar(True, pw)[0] == "ok" and v.leer(pw).silenciado
    assert v.poner(50, pw)[0] == "ok" and not v.leer(pw).silenciado
    assert v.silenciar(False, pw)[0] == "ok"


def test_cambiar_parte_del_nivel_real_de_la_salida_actual():
    pw = Pw()
    v.cambiar(+10, pw)
    assert round(pw.salidas["parlantes"][0], 2) == 0.80
    pw.cambiar_salida()
    v.cambiar(-10, pw)                                   # actúa sobre los auriculares, no sobre los parlantes
    assert round(pw.salidas["auriculares"][0], 2) == 0.20 and round(pw.salidas["parlantes"][0], 2) == 0.80


def test_sin_audio_o_cambio_ignorado():
    assert v.poner(30, lambda *a: "")[0] == "sin_audio"
    assert v.silenciar(True, lambda *a: "")[0] == "sin_audio"
    pw = Pw()
    sordo = lambda *a: pw(*a) if a[0] == "get-volume" else ""     # no aplica nada
    assert v.poner(10, sordo)[0] == "fallo"


def test_frases(monkeypatch):
    r = tools.match_shortcut("pon el volumen al cuarenta")
    assert r[0] == "volumen_pc" and r[1]["nivel"] == "cuarenta"
    assert tools.match_shortcut("sube el volumen")[1]["accion"] == "sube"
    assert tools.match_shortcut("silencia")[0] == "volumen_pc"
    r = tools.match_shortcut("sube el volumen de la tele")
    assert not r or r[0] != "volumen_pc"


def test_handler_usa_el_modulo(monkeypatch):
    pw = Pw()
    monkeypatch.setattr(v, "_wpctl", pw)
    monkeypatch.setattr(v.leer, "__defaults__", (pw,))
    monkeypatch.setattr(v.poner, "__defaults__", (pw,))
    import tools.volumen_pc as t
    assert "40%" in t.handle_volumen_pc({"nivel": "cuarenta"})
