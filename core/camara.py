"""Foto de la webcam para el modelo de visión (V4L2 genérico, en vez del rpicam-still de la Pi)."""
import cv2
from PIL import Image


class Camara:
    """Muchas webcams UVC exponen varios /dev/video* (uno de captura y otro solo de metadatos), así
    que se prueban los índices en vez de asumir el 0. El último que funcionó se prueba primero; si
    deja de funcionar (se desconectó y volvió en otro nodo) se vuelve a buscar solo."""

    def __init__(self, rotacion=0, archivo="current_image.jpg", indices=range(5)):
        self.rotacion = rotacion
        self.archivo = archivo
        self.indices = list(indices)
        self._indice = None

    def _cuadro(self):
        candidatos = list(self.indices)
        if self._indice in candidatos:
            candidatos.remove(self._indice)
            candidatos.insert(0, self._indice)
        for idx in candidatos:
            cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            cuadro = None
            # Se descartan los primeros cuadros: la exposición y el balance de blancos automáticos
            # aún no se asientan y el primero suele salir negro o quemado.
            for _ in range(5):
                ok, cuadro = cap.read()
                if not ok:
                    cuadro = None
                    break
            cap.release()
            if cuadro is not None:
                self._indice = idx
                return cuadro
        self._indice = None
        return None

    def capturar(self):
        """Ruta de la foto guardada, o None si ninguna cámara dio un cuadro."""
        try:
            cuadro = self._cuadro()
            if cuadro is None:
                print("Camera Error: no /dev/video* device returned a usable frame", flush=True)
                return None
            img = Image.fromarray(cv2.cvtColor(cuadro, cv2.COLOR_BGR2RGB))
            if self.rotacion:
                img = img.rotate(self.rotacion, expand=True)
            img.save(self.archivo)
            return self.archivo
        except Exception as e:
            print(f"Camera Error: {e}", flush=True)
            return None
