"""Wake word personal: cabeza (regresión logística o red pequeña) sobre los embeddings de openWakeWord.

El modelo original (`wakeword.onnx`) solo reconoce «hey bmo» en inglés y mal con tu voz. Aquí se
reutiliza el extractor de openWakeWord (melspectrograma + speech_embedding, 16 vectores de 96 por
ventana de 1,28 s) y se pone encima una regresión logística entrenada con tus grabaciones
(`benchmarks/entrenar_wakeword.py`). Para evitar falsas activaciones se exige que `frames`
fragmentos de 80 ms seguidos superen el umbral (`ConfirmadorPersistente`).

`DetectorCabeza` imita la interfaz que usa `audio/fast_wakeword.py` del `Model` de openWakeWord
(`predict`, `prediction_buffer`, `reset`), así que encaja sin cambiar el bucle de escucha. El
puntaje que publica ya es el persistente (mínimo de los últimos `frames`).

En producción solo hace falta numpy + el extractor de openWakeWord (no scikit-learn).
"""
import os
from collections import deque

import numpy as np

CHUNK = 1280                 # 80 ms a 16 kHz
FRAMES_CONTEXTO = 16         # vectores de embedding por ventana (1,28 s)
DIM_ENTRADA = FRAMES_CONTEXTO * 96
NOMBRE = "bmo_personal"


def guardar_cabeza(ruta, media, escala, coef, intercepto, w_oculta=None, b_oculta=None, **meta):
    """Guarda la cabeza en un .npz autocontenido (sin pickle). `meta`: umbral, frames, frases...

    Sin `w_oculta` es una regresión logística. Con `w_oculta` (1536, h) y `b_oculta` (h,) es una red
    de una capa oculta ReLU (MLPClassifier de scikit-learn): `coef` (h,) e `intercepto` son la salida.
    """
    extra = {}
    if w_oculta is not None:
        extra = dict(w_oculta=np.asarray(w_oculta, np.float64), b_oculta=np.asarray(b_oculta, np.float64).reshape(-1))
    np.savez(
        ruta,
        media=np.asarray(media, np.float64),
        escala=np.asarray(escala, np.float64),
        coef=np.asarray(coef, np.float64).reshape(-1),
        intercepto=np.float64(np.asarray(intercepto).reshape(-1)[0]),
        meta=np.array(repr(meta)),
        **extra,
    )


class CabezaWakeWord:
    def __init__(self, media, escala, coef, intercepto, meta=None, w_oculta=None, b_oculta=None):
        self.media, self.escala = media, escala
        self.coef, self.intercepto = coef, float(intercepto)
        self.w_oculta, self.b_oculta = w_oculta, b_oculta
        self.meta = meta or {}

    @property
    def tipo(self):
        return "mlp" if self.w_oculta is not None else "lineal"

    @classmethod
    def cargar(cls, ruta):
        import ast
        d = np.load(ruta, allow_pickle=False)
        oculta = (d["w_oculta"], d["b_oculta"]) if "w_oculta" in d.files else (None, None)
        return cls(d["media"], d["escala"], d["coef"], d["intercepto"], ast.literal_eval(str(d["meta"])), *oculta)

    def probabilidad(self, x):
        """x: (1536,) o (n, 1536). Devuelve un array de probabilidades (n,)."""
        x = np.atleast_2d(np.asarray(x, np.float64))
        h = (x - self.media) / self.escala
        if self.w_oculta is not None:
            h = np.maximum(h @ self.w_oculta + self.b_oculta, 0.0)
        z = h @ self.coef + self.intercepto
        return 1.0 / (1.0 + np.exp(-z))


class ConfirmadorPersistente:
    """Puntaje = mínimo de las últimas `n` probabilidades (0 mientras no haya `n`)."""

    def __init__(self, n=3):
        self.n = max(1, int(n))
        self.ultimas = deque(maxlen=self.n)

    def actualizar(self, p):
        self.ultimas.append(float(p))
        return min(self.ultimas) if len(self.ultimas) == self.n else 0.0

    def reset(self):
        self.ultimas.clear()


def puntaje_persistente(probs, n):
    """Versión por lotes de ConfirmadorPersistente: máximo, sobre el clip, de los mínimos móviles."""
    p = np.asarray(probs, np.float64)
    if len(p) < n:
        return 0.0
    if n <= 1:
        return float(p.max())
    return float(np.max(np.min(np.stack([p[i:len(p) - n + 1 + i] for i in range(n)]), axis=0)))


def crear_features():
    from openwakeword.utils import AudioFeatures
    return AudioFeatures()


def vectores_por_fragmento(features, audio_int16):
    """Pasa el audio en fragmentos de 1280 y devuelve (n, 1536): un vector por fragmento.
    Mismo cálculo que hace DetectorCabeza en vivo."""
    out = []
    for i in range(0, len(audio_int16) - CHUNK + 1, CHUNK):
        features(audio_int16[i:i + CHUNK])
        out.append(features.get_features(FRAMES_CONTEXTO)[0].reshape(-1).copy())
    return np.stack(out) if out else np.zeros((0, DIM_ENTRADA), np.float32)


class DetectorCabeza:
    """Sustituto del `Model` de openWakeWord para `audio/fast_wakeword.py`.

    - Debe recibir TODOS los fragmentos (`sin_compuerta = True`): el extractor es de streaming y
      saltarse fragmentos silenciosos lo desincroniza respecto al entrenamiento.
    - Tras `reset()` ignora `calentamiento` fragmentos (por defecto los 16 de la ventana) para que
      el «bmo» que acaba de disparar, aún en el búfer de features, no vuelva a disparar.
    """

    sin_compuerta = True

    def __init__(self, cabeza, frames=3, features=None, calentamiento=FRAMES_CONTEXTO, nombre=NOMBRE):
        self.cabeza = cabeza
        self.features = features if features is not None else crear_features()
        self.confirmador = ConfirmadorPersistente(frames)
        self.calentamiento = calentamiento
        self.nombre = nombre
        self.audio = deque(maxlen=16000 * 4)
        self.reset()

    @classmethod
    def cargar(cls, ruta, frames=None):
        cabeza = CabezaWakeWord.cargar(ruta)
        return cls(cabeza, frames=frames or cabeza.meta.get("frames", 3))

    def predict(self, chunk_int16):
        chunk = np.asarray(chunk_int16, np.int16).reshape(-1)
        self.audio.extend(chunk.tolist())
        self.features(chunk)
        if self._por_calentar > 0:
            self._por_calentar -= 1
            puntaje = 0.0
        else:
            x = self.features.get_features(FRAMES_CONTEXTO)[0].reshape(-1)
            puntaje = self.confirmador.actualizar(self.cabeza.probabilidad(x)[0])
        self.prediction_buffer[self.nombre].append(float(puntaje))
        return {self.nombre: float(puntaje)}

    def reset(self):
        self.confirmador.reset()
        self._por_calentar = self.calentamiento
        self.prediction_buffer = {self.nombre: deque([0.0], maxlen=30)}

    def audio_reciente(self, segundos=2.0):
        """Últimos `segundos` de audio recibido (int16), para guardar activaciones."""
        n = int(segundos * 16000)
        datos = list(self.audio)[-n:]
        return np.array(datos, np.int16)


class DetectorVarias:
    """Varias cabezas (una por palabra de despertar: «bmo», «oriel») sobre un solo extractor de
    features. Cada una tiene su confirmador y su umbral (`umbrales`, que lee fast_wakeword); publica
    un puntaje por nombre en `prediction_buffer`, así que dispara la que supere el suyo."""

    sin_compuerta = True

    def __init__(self, cabezas, features=None, calentamiento=FRAMES_CONTEXTO):
        """cabezas: lista de (nombre, CabezaWakeWord, frames, umbral)."""
        self.cabezas = [(n, c, ConfirmadorPersistente(fr)) for n, c, fr, _ in cabezas]
        self.umbrales = {n: float(u) for n, _, _, u in cabezas}
        self.features = features if features is not None else crear_features()
        self.calentamiento = calentamiento
        self.audio = deque(maxlen=16000 * 4)
        self.reset()

    def predict(self, chunk_int16):
        chunk = np.asarray(chunk_int16, np.int16).reshape(-1)
        self.audio.extend(chunk.tolist())
        self.features(chunk)
        x = None
        if self._por_calentar > 0:
            self._por_calentar -= 1
        else:
            x = self.features.get_features(FRAMES_CONTEXTO)[0].reshape(-1)
        out = {}
        for nombre, cabeza, conf in self.cabezas:
            puntaje = 0.0 if x is None else conf.actualizar(cabeza.probabilidad(x)[0])
            self.prediction_buffer[nombre].append(float(puntaje))
            out[nombre] = float(puntaje)
        return out

    def reset(self):
        for _, _, conf in self.cabezas:
            conf.reset()
        self._por_calentar = self.calentamiento
        self.prediction_buffer = {n: deque([0.0], maxlen=30) for n, _, _ in self.cabezas}

    def audio_reciente(self, segundos=2.0):
        n = int(segundos * 16000)
        return np.array(list(self.audio)[-n:], np.int16)


def guardar_activacion(detector, directorio, puntaje, segundos=2.0):
    """Guarda el audio que disparó el wake word (16 kHz mono int16) y devuelve la ruta.
    Devuelve None si el detector no guarda audio (modelo original de openWakeWord)."""
    import time
    import wave
    from pathlib import Path
    if not hasattr(detector, "audio_reciente"):
        return None
    audio = detector.audio_reciente(segundos)
    destino = Path(directorio)
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / f"{time.strftime('%Y%m%d-%H%M%S')}_{puntaje:.2f}.wav"
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(audio.tobytes())
    return ruta


def _modelo_original(ruta):
    """El Model de openWakeWord (su API cambió el nombre del argumento entre versiones)."""
    from openwakeword.model import Model
    try:
        return Model(wakeword_model_paths=[ruta])
    except TypeError:
        return Model(wakeword_models=[ruta])


def _cargar_varias(config, rutas, log):
    """DetectorVarias con cada cabeza de `rutas`. `wake_word_threshold`/`wake_word_frames`, si
    están, valen para todas; si no, cada una usa los guardados en su archivo."""
    umbral_cfg, frames_cfg = config.get("wake_word_threshold"), config.get("wake_word_frames")
    cabezas = []
    for r in rutas:
        cabeza = CabezaWakeWord.cargar(r)
        nombre = os.path.splitext(os.path.basename(r))[0]
        umbral = float(umbral_cfg if umbral_cfg is not None else cabeza.meta.get("umbral", 0.9))
        frames = int(frames_cfg or cabeza.meta.get("frames", 3))
        cabezas.append((nombre, cabeza, frames, umbral))
        log(f"[INIT] Wake word personal cargado ({r}, umbral {umbral}, {frames} fragmentos, "
            f"frases: {cabeza.meta.get('frases')}).")
    detector = DetectorVarias(cabezas)
    return detector, min(detector.umbrales.values())


def umbral_orion(config, detector):
    valor = config.get("wake_word_orion_threshold")
    if valor is None:
        valor = detector.cabeza.meta.get("umbral", 0.9)
    valor = float(valor)
    if not 0 < valor < 1:
        raise ValueError("El umbral de Orión debe estar entre cero y uno")
    return valor


def cargar_detector(config, modelo_original, umbral_original=0.5, avisar=True):
    """(detector, umbral) del wake word: la cabeza personal de `wake_word_head` si existe y carga;
    si no, el modelo original de openWakeWord. (None, umbral) si no hay ninguno.

    Cada llamada devuelve una instancia nueva (con su propio estado): el vigilante de barge-in
    necesita la suya. `avisar=False` calla los mensajes de carga."""
    def log(msg):
        if avisar:
            print(msg, flush=True)

    cabeza = config.get("wake_word_head") or ""
    orion = config.get("wake_word_orion")
    if orion and os.path.isfile(orion):
        try:
            detector = DetectorCabeza.cargar(orion, frames=config.get("wake_word_frames"))
            detector.nombre = "orion"
            detector.reset()
            umbral = umbral_orion(config, detector)
            log(f"[INIT] Orión activo (umbral {umbral}).")
            return detector, umbral
        except Exception as e:
            log(f"[WAKE] No se pudo cargar Orión ({e}).")
    if config.get("solo_orion"):
        log("[WAKE] Orión aún no está disponible. Solo activación por teclado.")
        return None, umbral_original
    if isinstance(cabeza, (list, tuple)):     # varias palabras de despertar a la vez
        existentes = [r for r in cabeza if r and os.path.exists(r)]
        for r in cabeza:
            if r and r not in existentes:
                log(f"[WAKE] No existe {r}; sigo sin esa palabra.")
        if len(existentes) > 1:
            try:
                return _cargar_varias(config, existentes, log)
            except Exception as e:
                log(f"[WAKE] No se pudieron cargar las cabezas ({e}); pruebo solo la primera.")
        cabeza = existentes[0] if existentes else ""
    if cabeza:
        if not os.path.exists(cabeza):
            log(f"[WAKE] No existe {cabeza}; uso el modelo original (entrénalo con "
                "benchmarks/entrenar_wakeword.py).")
        else:
            try:
                detector = DetectorCabeza.cargar(cabeza, frames=config.get("wake_word_frames"))
                meta = detector.cabeza.meta
                umbral = config.get("wake_word_threshold")
                umbral = float(umbral if umbral is not None else meta.get("umbral", 0.9))
                log(f"[INIT] Wake word personal cargado ({cabeza}, umbral {umbral}, "
                    f"{detector.confirmador.n} fragmentos, frases: {meta.get('frases')}).")
                return detector, umbral
            except Exception as e:
                log(f"[WAKE] No se pudo cargar la cabeza personal ({e}); uso el modelo original.")
    try:
        if not os.path.exists(modelo_original):
            log(f"[CRITICAL] Model not found: {modelo_original}")
            return None, umbral_original
        detector = _modelo_original(modelo_original)
        log("[INIT] Wake Word Loaded.")
        return detector, umbral_original
    except Exception as e:
        log(f"[CRITICAL] Failed to load model: {e}")
        return None, umbral_original
