"""D4: modo silencio explícito — la voz proactiva espera, la pantalla sale a su hora, y vuelve sola al terminar."""
import datetime as dt
import types

import tools
from core.recordatorios import interpretar
from core.silencio import ModoSilencio, fin_dicho
from tools.recordatorios import Vigilante


class Reloj:
    def __init__(self, t): self.t = t
    def __call__(self): return self.t


def test_fin_dicho_duracion_y_hora():
    ahora = dt.datetime(2026, 12, 17, 10, 0)
    assert fin_dicho("no me hables por una hora", ahora) == dt.datetime(2026, 12, 17, 11, 0)
    assert fin_dicho("modo silencio 30 minutos", ahora) == dt.datetime(2026, 12, 17, 10, 30)
    assert fin_dicho("hasta las 5", ahora) is not None
    assert fin_dicho("modo silencio", ahora) is None


def test_el_silencio_termina_solo_y_tiene_tope():
    r = Reloj(dt.datetime(2026, 12, 17, 10, 0))
    m = ModoSilencio(r)
    m.activar(r.t + dt.timedelta(minutes=10))
    assert m.activo()
    r.t += dt.timedelta(minutes=11)
    assert not m.activo()
    m.activar()                                   # sin fin dicho: tope de 12 h, no mudo para siempre
    r.t += dt.timedelta(hours=13)
    assert not m.activo()


def test_ordenes_por_atajo():
    ctx = types.SimpleNamespace(silencio=None)
    for frase in ["no me hables por una hora", "modo silencio", "activa el modo no molestar", "oye, no me molestes"]:
        m = tools.match_shortcut(frase, {})
        assert m and m[0] == "activar_silencio", frase
    for frase in ["ya puedes hablar", "quita el modo silencio", "termina el silencio"]:
        m = tools.match_shortcut(frase, {})
        assert m and m[0] == "terminar_silencio", frase
    for frase in ["no me hables así", "silencio de la noche es un poema"]:
        m = tools.match_shortcut(frase, {})
        assert not m or m[0] not in ("activar_silencio",), frase
    h = tools.execute_tool("activar_silencio", {"texto": "no me hables por una hora"}, ctx)
    assert ctx.silencio.activo() and "no te hablaré" in str(h)
    tools.execute_tool("terminar_silencio", {}, ctx)
    assert not ctx.silencio.activo()


def _mundo(tmp_path, disponible):
    from tests.test_entregas import Mundo
    tmp_path.mkdir(parents=True, exist_ok=True)
    m = Mundo(tmp_path)
    v = m.vigilante()
    v.disponible = disponible
    return m, v


def test_silencio_retiene_la_voz_pero_no_la_pantalla_y_habla_al_terminar(tmp_path):
    modo = ModoSilencio(lambda: m.ahora)
    m, v = _mundo(tmp_path, lambda: not modo.activo())
    m.vencido()
    modo.activar(m.ahora + dt.timedelta(minutes=30))
    v.revisar()
    assert len(m.vistos) == 1 and not m.dichos          # pantalla a la hora, voz espera
    m.ahora += dt.timedelta(minutes=31)
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 1    # al terminar el silencio habla; la pantalla no se repite
    m.dichos[0].al_sonar(True)
    v.revisar()
    assert len(m.dichos) == 1


def test_las_siete_situaciones_de_d4(tmp_path):
    """Cada fila de D4: (aviso visual, aviso hablado) con señales simuladas."""
    from core.multimedia import Sesion, situacion
    from core.turnos import BuzonAvisos
    # 1. trabajando y 2. escuchando música: a la hora, hablado y visual
    for lista in ([], [Sesion("org.mpris.MediaPlayer2.spotify", "spotify", "reproduciendo")]):
        m, v = _mundo(tmp_path / ("a" if not lista else "b"), lambda lista=lista: situacion(lista, ("kitty", ""), False).hablar)
        m.vencido(); v.revisar()
        assert len(m.vistos) == 1 and len(m.dichos) == 1
    # 3. vídeo: visual ya, voz cuando termine o se pause
    estado = {"lista": [Sesion("org.mpris.MediaPlayer2.chromium", "chromium", "reproduciendo")]}
    m, v = _mundo(tmp_path / "c", lambda: situacion(estado["lista"], ("Chromium", ""), False).hablar)
    m.vencido(); v.revisar()
    assert len(m.vistos) == 1 and not m.dichos
    estado["lista"] = [Sesion("org.mpris.MediaPlayer2.chromium", "chromium", "pausado")]
    v.revisar()
    assert len(m.dichos) == 1
    # 4. ausente: visual a la hora, voz al regresar
    m, v = _mundo(tmp_path / "d", lambda: True)
    m.presente = False
    m.vencido(); v.revisar()
    assert len(m.vistos) == 1 and not m.dichos
    m.presente = True; v.revisar()
    assert len(m.dichos) == 1
    # 5. conversando: el buzón retiene lo hablado hasta que acaba el turno
    dicho = []
    b = BuzonAvisos(dicho.append)
    b.empezar_turno(); b.avisar("Oye, te recuerdo X"); assert not dicho
    b.terminar_turno(); assert dicho == ["Oye, te recuerdo X"]
    # 6. silencio explícito: cubierto arriba. 7. suspendido: al reanudar, un solo aviso agrupado
    m, v = _mundo(tmp_path / "e", lambda: True)
    for t in ("recuérdame llamar a Juan en 1 hora", "recuérdame pagar el agua en 2 horas"):
        m.almacen.agregar(interpretar(t, m.ahora), m.ahora)
    m.ahora += dt.timedelta(hours=8)
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 2
