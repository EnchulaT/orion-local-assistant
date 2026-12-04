import numpy as np

import core.camara as camara


class CapturaFalsa:
    """Solo el índice `bueno` abre y da cuadros."""
    bueno = 2
    abiertos = []

    def __init__(self, idx, api=None):
        self.idx = idx
        CapturaFalsa.abiertos.append(idx)

    def isOpened(self):
        return self.idx == CapturaFalsa.bueno

    def set(self, *a):
        pass

    def read(self):
        return True, np.full((48, 64, 3), 128, np.uint8)

    def release(self):
        pass


def test_busca_el_indice_bueno_y_lo_recuerda(tmp_path, monkeypatch):
    monkeypatch.setattr(camara.cv2, "VideoCapture", CapturaFalsa)
    cam = camara.Camara(rotacion=90, archivo=str(tmp_path / "foto.jpg"))
    CapturaFalsa.abiertos = []
    ruta = cam.capturar()
    assert ruta == str(tmp_path / "foto.jpg") and CapturaFalsa.abiertos == [0, 1, 2]
    from PIL import Image
    assert Image.open(ruta).size == (48, 64)          # rotada 90°
    CapturaFalsa.abiertos = []
    cam.capturar()
    assert CapturaFalsa.abiertos == [2]               # el que funcionó va primero


def test_sin_camara_devuelve_none(tmp_path, monkeypatch):
    monkeypatch.setattr(camara.cv2, "VideoCapture", CapturaFalsa)
    monkeypatch.setattr(CapturaFalsa, "bueno", 99)
    assert camara.Camara(archivo=str(tmp_path / "f.jpg")).capturar() is None
