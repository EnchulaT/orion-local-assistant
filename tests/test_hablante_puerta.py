import numpy as np

from audio.hablante import PuertaVoz, cargar_puerta


class Falso:
    def __init__(self, valor=None, error=None):
        self.valor = valor
        self.error = error
        self.llamadas = 0

    def parecido(self, muestras, sr):
        self.llamadas += 1
        if self.error:
            raise self.error
        return self.valor


AUDIO = np.zeros(16000, np.float32)


def test_apagada_no_llama_al_verificador():
    f = Falso(0.1)
    ok, motivo = PuertaVoz(None, f).aceptar(AUDIO, 16000)
    assert ok is True
    assert motivo == "puerta apagada"
    assert f.llamadas == 0


def test_umbral_acepta_y_rechaza_con_el_numero():
    ok, _ = PuertaVoz(0.6, Falso(0.8)).aceptar(AUDIO, 16000)
    assert ok is True
    ok, motivo = PuertaVoz(0.6, Falso(0.4)).aceptar(AUDIO, 16000)
    assert ok is False
    assert "0.40" in motivo


def test_sin_parecido_acepta():
    ok, motivo = PuertaVoz(0.6, Falso(None)).aceptar(AUDIO, 16000)
    assert ok is True
    assert "sin perfil" in motivo or "corto" in motivo


def test_error_del_verificador_acepta_y_lo_dice():
    ok, motivo = PuertaVoz(0.6, Falso(error=RuntimeError("boom"))).aceptar(AUDIO, 16000)
    assert ok is True
    assert "boom" in motivo


def test_sin_verificador_acepta():
    ok, _ = PuertaVoz(0.6, None).aceptar(AUDIO, 16000)
    assert ok is True


def test_cargar_puerta_apagada_no_carga_modelo():
    p = cargar_puerta({"voz_puerta_min": None, "charla_modelo_voz": "/no/existe.onnx"})
    assert p.umbral is None
    assert p.verificador is None
