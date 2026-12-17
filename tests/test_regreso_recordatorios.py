"""R05: el evento de regreso/app se conserva hasta poder comunicarlo; los recibos viejos no pisan ediciones;
«ya lo hice» solo se refiere a un aviso que de verdad sonó."""
import datetime as dt

from tests.test_recuperacion import MundoD13
from tools.recordatorios import REINTENTO_S
from tools import recordatorios as rec
from types import SimpleNamespace


def _ctx(m):
    rec._estado["almacen"] = m.almacen
    return SimpleNamespace(config={})


class Presente:
    """Presencia controlable: False = ausente, True = presente."""
    def __init__(self):
        self.valor = True

    def hay_alguien(self, *a, **k):
        return self.valor


def _mundo(tmp_path, texto="recuérdame llamar a Juan cuando vuelva"):
    m = MundoD13(tmp_path)
    m.crear(texto)
    return m


def _vig(m, pres):
    v = m.vigilante()
    for nombre in ("presente", "presencia"):
        if hasattr(v, nombre):
            pass
    return v


def test_el_regreso_se_guarda_en_disco_aunque_la_voz_no_pueda(tmp_path):
    m = _mundo(tmp_path)
    (r,) = m.almacen.activos()
    assert r.al_volver
    v = m.vigilante()
    v._marcar_evento(r, "regreso")
    (r,) = m.almacen.activos()
    assert v._entrega(r, "regreso") == "pendiente"
    # «reinicio»: otro vigilante sobre el mismo almacén sigue viendo el evento pendiente
    v2 = m.vigilante()
    (r2,) = m.almacen.activos()
    assert v2._entrega(r2, "regreso") == "pendiente"


def test_una_edicion_sube_rev_y_un_recibo_viejo_no_marca_nada(tmp_path):
    m = _mundo(tmp_path, "recuérdame llamar a Juan en 1 hora")
    m.suspender(2)
    v = m.vigilante()
    v.revisar()
    (r,) = m.almacen.activos()
    rev0 = int(r.rev or 0)
    m.almacen.marcar(r.id, cuando=r.cuando, texto="llamar a Pedro")      # edición del usuario, misma ocurrencia
    (r,) = m.almacen.activos()
    assert int(r.rev or 0) == rev0 + 1
    m.dichos[0].al_sonar(True)                                            # recibo de la versión anterior
    (r,) = m.almacen.activos()
    assert not r.avisado
    assert rec._estado.get("ultimos") != [r.id]


def test_marcar_entregas_no_cuenta_como_edicion(tmp_path):
    m = _mundo(tmp_path, "recuérdame llamar a Juan en 1 hora")
    (r,) = m.almacen.activos()
    rev0 = int(r.rev or 0)
    m.almacen.marcar(r.id, avisado=True)
    (r,) = m.almacen.activos() or m.almacen.historicos()[:1]
    assert int(r.rev or 0) == rev0


def test_ya_lo_hice_no_ve_un_aviso_que_no_sono(tmp_path):
    m = _mundo(tmp_path, "recuérdame llamar a Juan en 1 hora")
    m.suspender(2)
    rec._estado["ultimos"] = []
    m.vigilante().revisar()                         # el aviso se envía pero NO suena todavía
    out = rec.handle_completar_contexto({"texto": "ya lo hice"}, _ctx(m))
    assert "No sé" in out and len(m.almacen.activos()) == 1
    m.dichos[0].al_sonar(True)                      # ahora sí sonó
    out = rec.handle_completar_contexto({"texto": "ya lo hice"}, _ctx(m))
    assert out.startswith("SAY::Listo") and m.almacen.activos() == []


def _ausente_y_vuelve_en_video(m, v):
    """Estabas, te fuiste, volviste mientras sonaba un vídeo (voz no disponible)."""
    m.presente = False
    v.revisar()
    m.disponible = False
    m.presente = True
    v.revisar()                                     # el regreso ocurre aquí, sin poder hablar


def test_regreso_durante_video_se_entrega_al_pausar_sin_segunda_ausencia(tmp_path):
    m = _mundo(tmp_path)
    v = m.vigilante()
    _ausente_y_vuelve_en_video(m, v)
    assert m.dichos == []                           # el vídeo no se interrumpe
    m.disponible = True                             # pausa
    v.revisar()
    assert len(m.dichos) == 1 and "Ya volviste" in m.dichos[0]
    assert "llamar a Juan" in m.dichos[0]


def test_regreso_sobrevive_a_un_reinicio_antes_de_poder_hablar(tmp_path):
    m = _mundo(tmp_path)
    v = m.vigilante()
    _ausente_y_vuelve_en_video(m, v)
    v2 = m.vigilante()                              # el agente se reinicia con el aviso aún sin decir
    m.disponible = True
    v2.revisar()
    assert len(m.dichos) == 1 and "Ya volviste" in m.dichos[0]


def test_regreso_con_fallo_de_voz_se_reintenta_y_no_se_repite_tras_sonar(tmp_path):
    m = _mundo(tmp_path)
    v = m.vigilante()
    m.presente = False
    v.revisar()
    m.presente = True
    v.revisar()
    assert len(m.dichos) == 1
    m.dichos[0].al_sonar(False)                     # la voz falló
    m.ahora += dt.timedelta(seconds=REINTENTO_S + 1)
    v.revisar()
    assert len(m.dichos) == 2                       # se reintenta sin otra ausencia
    m.dichos[1].al_sonar(True)
    m.ahora += dt.timedelta(seconds=REINTENTO_S + 1)
    v.revisar()
    assert len(m.dichos) == 2 and m.almacen.activos()[0].avisado


def test_sin_regreso_no_avisa_aunque_haya_pasado_tiempo(tmp_path):
    m = _mundo(tmp_path)
    v = m.vigilante()
    for _ in range(3):
        v.revisar()
    assert m.dichos == []


def test_edicion_con_aviso_en_vuelo_no_es_pisada_por_su_recibo(tmp_path):
    m = _mundo(tmp_path)
    v = m.vigilante()
    m.presente = False
    v.revisar()
    m.presente = True
    v.revisar()
    (r,) = m.almacen.activos()
    m.almacen.marcar(r.id, texto="llamar a Pedro")   # el usuario edita mientras suena
    m.dichos[0].al_sonar(True)
    (r,) = m.almacen.activos()
    assert not r.avisado and r.texto == "llamar a Pedro"


def test_permisos_completar_posponer_reprogramar_son_reversibles():
    from core.permisos import Permisos
    nombres = ("completar_contexto", "posponer_recordatorio", "reprogramar_recordatorio")
    p = Permisos({"internet": True}, pantalla=lambda n, a, o: False)
    p.verificar = lambda: True                      # voz verificada: pasa sin pedir pantalla
    assert all(p.decidir(n, {}) == "voz" for n in nombres)
    p2 = Permisos({"internet": True}, pantalla=lambda n, a, o: False)
    p2.iniciar("REMOTO")                            # sin voz verificada ni pantalla: se deniega
    assert all(p2.decidir(n, {}) == "denegado" for n in nombres)
