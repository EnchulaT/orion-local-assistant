from core import multimedia as m

NOMBRES = "(['org.freedesktop.DBus', 'org.mpris.MediaPlayer2.spotify', 'org.mpris.MediaPlayer2.chromium.instance99', ':1.5'],)"
DATOS = {
    "org.mpris.MediaPlayer2.spotify": ("(<'Paused'>,)",
        "(<{'xesam:title': <'Don\\'t Stop'>, 'xesam:artist': <['Queen', 'X']>}>,)"),
    "org.mpris.MediaPlayer2.chromium.instance99": ("(<'Playing'>,)",
        "(<{'xesam:title': <'¿Cuánto cuesta?'>, 'xesam:artist': <['Pan Real']>}>,)"),
}


def gdbus_de(datos=DATOS, nombres=NOMBRES):
    def g(*a):
        if "org.freedesktop.DBus.ListNames" in a:
            return nombres
        bus = a[a.index("--dest") + 1]
        if bus not in datos:
            return ""
        return datos[bus][0] if a[-1] == "PlaybackStatus" else datos[bus][1]
    return g


def test_sesiones_activas_y_pausadas_juntas_la_que_suena_primero():
    s = m.sesiones(gdbus_de())
    assert [(x.app, x.estado) for x in s] == [("chromium", "reproduciendo"), ("spotify", "pausado")]
    assert s[1].titulo == "Don't Stop" and s[1].artista == "Queen"
    assert [x.app for x in m.reproduciendo(gdbus_de())] == ["chromium"]


def test_sin_reproductores_o_sin_dbus():
    assert m.sesiones(lambda *a: "") == []
    assert m.sesiones(gdbus_de(nombres="(['org.freedesktop.DBus'],)")) == []
    assert m.reproduciendo(gdbus_de(nombres="(['org.freedesktop.DBus'],)")) == []


def test_estado_desconocido_o_sin_metadatos_no_rompe():
    d = {"org.mpris.MediaPlayer2.vlc": ("", "")}
    s = m.sesiones(gdbus_de(d, "(['org.mpris.MediaPlayer2.vlc'],)"))
    assert s[0].estado == "detenido" and s[0].titulo == "" and not s[0].sonando


def test_simultaneas_ordena_reproduciendo_pausado_detenido():
    d = {f"org.mpris.MediaPlayer2.{n}": (f"(<'{e}'>,)", "") for n, e in
         [("a", "Stopped"), ("b", "Paused"), ("c", "Playing"), ("d", "Playing")]}
    nombres = "([" + ",".join(f"'org.mpris.MediaPlayer2.{n}'" for n in "abcd") + "],)"
    assert [x.app for x in m.sesiones(gdbus_de(d, nombres))] == ["c", "d", "b", "a"]
