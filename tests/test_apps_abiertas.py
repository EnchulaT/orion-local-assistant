"""D21: «cuando abra X» se dispara en la transición cerrada → abierta, una sola vez."""
import datetime as dt
from types import SimpleNamespace

from tests.test_recuperacion import MundoD13


class MundoApp(MundoD13):
    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        self.ventana = ("", "")

    def vigilante(self):
        v = super().vigilante()
        mundo = self

        class Presencia:
            ventana = property(lambda s: mundo.ventana)
            actualizar = marcar_actividad = staticmethod(lambda: None)
            presente = staticmethod(lambda: mundo.presente)
        v.presencia = Presencia()
        return v


def _con(tmp_path):
    m = MundoApp(tmp_path)
    m.crear("recuérdame revisar las ofertas la próxima vez que abra Steam")
    return m


def test_cerrada_y_luego_abierta_avisa_una_vez_aunque_haya_varias_lecturas(tmp_path):
    m = _con(tmp_path)
    v = m.vigilante()
    v.revisar()
    assert m.dichos == []
    m.ventana = ("steam", "Steam")
    for _ in range(4):
        v.revisar()
    assert len(m.dichos) == 1 and "steam" in m.dichos[0].lower()
    m.dichos[0].al_sonar(True)
    for _ in range(3):
        v.revisar()
    assert len(m.dichos) == 1


def test_ya_abierta_al_crear_no_avisa_hasta_que_se_cierre_y_se_abra(tmp_path):
    m = MundoApp(tmp_path)
    m.ventana = ("steam", "Steam")
    m.crear("recuérdame revisar las ofertas la próxima vez que abra Steam")
    v = m.vigilante()
    v.revisar()
    v.revisar()
    assert m.dichos == []
    m.ventana = ("kitty", "terminal")
    v.revisar()
    m.ventana = ("steam", "Steam")
    v.revisar()
    assert len(m.dichos) == 1


def test_si_se_abre_durante_un_video_espera_a_poder_hablar(tmp_path):
    m = _con(tmp_path)
    v = m.vigilante()
    v.revisar()
    m.disponible = False
    m.ventana = ("steam", "Steam")
    v.revisar()
    m.ventana = ("firefox", "video")
    v.revisar()
    assert m.dichos == []
    m.disponible = True
    v.revisar()
    assert len(m.dichos) == 1
