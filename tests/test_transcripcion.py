import pytest

from audio.transcripcion import SinSTT, Transcriptor


class Motor:
    def __init__(self, texto):
        self.texto = texto

    def transcribe(self, ruta):
        return self.texto


class Oyente:
    def __init__(self, texto):
        self.texto = texto
        self.descartado = False

    def terminar(self):
        return self.texto

    def descartar(self):
        self.descartado = True


def test_parakeet_y_ultimo_motor():
    t = Transcriptor({})
    t.parakeet = Motor("hola")
    assert t.transcribir("x.wav") == "hola" and t.ultimo_motor == "Parakeet"


def test_sin_texto_no_hay_turno():
    t = Transcriptor({})
    t.parakeet = Motor("")
    assert t.transcribir("x.wav") is None


def test_oyente_en_vivo_tambien_en_confirmacion():
    t = Transcriptor({})
    t.guardar_oyente(Oyente("sí, dale"), hubo_audio=True)
    assert t.transcribir("x.wav", prompt_confirmacion="sí, no") == "sí, dale"
    assert t.ultimo_motor == "Nemotron"


def test_oyente_sin_audio_o_reemplazado_se_descarta():
    t = Transcriptor({})
    o = Oyente("x")
    t.guardar_oyente(o, hubo_audio=False)
    assert o.descartado
    o2 = Oyente("y")
    t.guardar_oyente(o2, hubo_audio=True)
    assert t.nuevo_oyente() is None and o2.descartado                             # sin Nemotron: None


def test_aplica_las_correcciones_personales():
    t = Transcriptor({"stt_correcciones": {"bimo": "BMO"}})
    t.parakeet = Motor("Bimo, abre la tele")
    assert t.transcribir("x.wav") == "BMO, abre la tele"


def test_sin_modelo_no_arranca(tmp_path):
    with pytest.raises(SinSTT):
        Transcriptor({"stt_engine": "nemotron", "nemotron_dir": str(tmp_path / "no")}).cargar()
