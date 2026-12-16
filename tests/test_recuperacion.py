"""D13: tras una suspensión o reinicio, lo vencido se agrupa y ninguna tarea desaparece."""
import datetime as dt

from core.recordatorios import interpretar
from tests.test_entregas import Mundo


class MundoD13(Mundo):
    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        self.disponible = True            # False = vídeo o modo silencio

    def vigilante(self):
        v = super().vigilante()
        v.disponible = lambda: self.disponible
        return v

    def crear(self, texto):
        return self.almacen.agregar(interpretar(texto, self.ahora), self.ahora)

    def suspender(self, horas):
        self.ahora += dt.timedelta(hours=horas)


def _tres(m):
    for t in ("recuérdame llamar a Juan en 1 hora", "recuérdame pagar el agua en 2 horas",
              "recuérdame sacar la ropa en 3 horas"):
        m.crear(t)
    m.suspender(8)


def test_suspension_cruzando_varios_plazos_da_un_solo_aviso_con_todo(tmp_path):
    m = MundoD13(tmp_path)
    _tres(m)
    v = m.vigilante()
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 3
    for parte in ("llamar a Juan", "pagar el agua", "sacar la ropa"):
        assert parte in m.dichos[0]
    assert all(not r.avisado for r in m.almacen.activos())      # aún no sonó
    m.dichos[0].al_sonar(True)
    assert all(r.avisado and not r.hecho for r in m.almacen.activos())
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 3


def test_dos_reinicios_sin_recibo_no_pierden_nada_y_repiten_agrupado(tmp_path):
    m = MundoD13(tmp_path)
    _tres(m)
    m.vigilante().revisar()
    m.vigilante().revisar()                 # reinicio 1: envío incierto
    assert len(m.dichos) == 2 and "No sé si alcanzaste" in m.dichos[1]
    m.vigilante().revisar()                 # reinicio 2: sigue en vuelo, no se duplica
    assert len(m.dichos) == 3
    m.dichos[2].al_sonar(True)
    m.vigilante().revisar()
    assert len(m.dichos) == 3 and len(m.almacen.activos()) == 3


def test_video_o_silencio_retienen_la_voz_pero_no_la_pantalla(tmp_path):
    m = MundoD13(tmp_path)
    _tres(m)
    m.disponible = False
    v = m.vigilante()
    v.revisar()
    v.revisar()
    assert m.dichos == [] and len(m.vistos) == 3
    assert all(not r.avisado for r in m.almacen.activos())
    m.disponible = True                     # terminó el vídeo
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 3


def test_ausente_y_con_video_espera_a_las_dos_cosas(tmp_path):
    m = MundoD13(tmp_path)
    _tres(m)
    m.presente, m.disponible = False, False
    v = m.vigilante()
    v.revisar()
    m.presente = True
    v.revisar()
    assert m.dichos == []
    m.disponible = True
    v.revisar()
    assert len(m.dichos) == 1


def test_uno_solo_sigue_diciendose_como_antes(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan en 1 hora")
    m.suspender(5)
    m.vigilante().revisar()
    assert len(m.dichos) == 1 and "te tocaba" in m.dichos[0]
