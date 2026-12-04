import numpy as np

from audio.wakeword_head import (
    CabezaWakeWord,
    ConfirmadorPersistente,
    DIM_ENTRADA,
    DetectorCabeza,
    guardar_cabeza,
    puntaje_persistente,
)


def test_confirmador_exige_n_seguidos():
    c = ConfirmadorPersistente(3)
    assert [c.actualizar(p) for p in (0.95, 0.95)] == [0.0, 0.0]
    assert c.actualizar(0.92) == 0.92          # tres seguidos: el mínimo de los tres
    assert c.actualizar(0.1) == 0.1            # uno bajo rompe la racha
    c.reset()
    assert c.actualizar(0.99) == 0.0


def test_puntaje_persistente_es_maximo_de_minimos_moviles():
    assert puntaje_persistente([0.1, 0.9, 0.95, 0.93, 0.2], 3) == 0.9
    assert puntaje_persistente([0.9, 0.1, 0.9, 0.1], 2) == 0.1
    assert puntaje_persistente([0.4], 3) == 0.0


def test_cabeza_ida_y_vuelta(tmp_path):
    rng = np.random.default_rng(0)
    media, escala = rng.normal(size=DIM_ENTRADA), rng.uniform(0.5, 2, DIM_ENTRADA)
    coef = rng.normal(size=DIM_ENTRADA) * 0.01
    ruta = tmp_path / "cabeza.npz"
    guardar_cabeza(ruta, media, escala, coef, -0.3, umbral=0.9, frames=3, frases=["bmo"])
    cab = CabezaWakeWord.cargar(ruta)
    x = rng.normal(size=(4, DIM_ENTRADA))
    esperado = 1 / (1 + np.exp(-(((x - media) / escala) @ coef - 0.3)))
    assert np.allclose(cab.probabilidad(x), esperado)
    assert cab.meta["umbral"] == 0.9 and cab.meta["frases"] == ["bmo"]


class FeaturesFalsas:
    """Imita AudioFeatures: un vector por fragmento, igual al pico del fragmento."""
    def __init__(self):
        self.buffer = np.zeros((16, DIM_ENTRADA // 16), np.float32)

    def __call__(self, chunk):
        fila = np.full((1, DIM_ENTRADA // 16), float(np.max(chunk)), np.float32)
        self.buffer = np.vstack([self.buffer, fila])[-16:]

    def get_features(self, n):
        return self.buffer[-n:][None]


class CabezaUmbral:
    """Probabilidad 0.99 si el último vector es 'fuerte', 0.01 si no."""
    meta = {"umbral": 0.9, "frames": 3}

    def probabilidad(self, x):
        return np.array([0.99 if x[-1] > 100 else 0.01])


def test_detector_imita_la_interfaz_de_openwakeword():
    det = DetectorCabeza(CabezaUmbral(), frames=3, features=FeaturesFalsas(), calentamiento=2)
    fuerte, debil = np.full(1280, 1000, np.int16), np.zeros(1280, np.int16)
    puntajes = []
    for chunk in (fuerte, fuerte, fuerte, fuerte, fuerte, debil):
        det.predict(chunk)
        puntajes.append(list(det.prediction_buffer[det.nombre])[-1])
    # 2 fragmentos de calentamiento a 0; luego hacen falta 3 fuertes seguidos
    assert puntajes == [0.0, 0.0, 0.0, 0.0, 0.99, 0.01]
    det.reset()
    det.predict(fuerte)
    assert list(det.prediction_buffer[det.nombre])[-1] == 0.0
    assert det.sin_compuerta is True


def test_detector_guarda_audio_reciente():
    det = DetectorCabeza(CabezaUmbral(), frames=1, features=FeaturesFalsas(), calentamiento=0)
    for k in range(30):
        det.predict(np.full(1280, k, np.int16))
    ult = det.audio_reciente(0.16)
    assert len(ult) == 2560 and ult[0] == 28 and ult[-1] == 29


def test_guardar_activacion(tmp_path):
    import wave
    from audio.wakeword_head import guardar_activacion
    det = DetectorCabeza(CabezaUmbral(), frames=1, features=FeaturesFalsas(), calentamiento=0)
    for _ in range(40):
        det.predict(np.full(1280, 7, np.int16))
    ruta = guardar_activacion(det, tmp_path / "act", 0.934)
    assert ruta.parent == tmp_path / "act" and ruta.name.endswith("_0.93.wav")
    with wave.open(str(ruta)) as w:
        assert w.getframerate() == 16000 and w.getnframes() == 32000
    assert guardar_activacion(object(), tmp_path / "act", 0.9) is None   # modelo original: no guarda


def test_cabeza_mlp_igual_que_sklearn(tmp_path):
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(0)
    X = rng.normal(size=(300, DIM_ENTRADA))
    y = (X[:, 0] * X[:, 1] > 0).astype(int)
    esc = StandardScaler().fit(X)
    mlp = MLPClassifier((8,), max_iter=50, random_state=0).fit(esc.transform(X), y)
    ruta = tmp_path / "mlp.npz"
    guardar_cabeza(ruta, esc.mean_, esc.scale_, mlp.coefs_[1], mlp.intercepts_[1][0],
                   w_oculta=mlp.coefs_[0], b_oculta=mlp.intercepts_[0], umbral=0.8)
    cab = CabezaWakeWord.cargar(ruta)
    assert cab.meta["umbral"] == 0.8
    np.testing.assert_allclose(cab.probabilidad(X[:20]), mlp.predict_proba(esc.transform(X[:20]))[:, 1], rtol=1e-9)


def test_cabeza_lineal_sigue_cargando(tmp_path):
    ruta = tmp_path / "lin.npz"
    guardar_cabeza(ruta, np.zeros(DIM_ENTRADA), np.ones(DIM_ENTRADA), np.zeros(DIM_ENTRADA), 0.0)
    assert CabezaWakeWord.cargar(ruta).probabilidad(np.zeros(DIM_ENTRADA))[0] == 0.5


def test_cargar_detector_sin_modelos_devuelve_none(tmp_path):
    from audio.wakeword_head import cargar_detector
    config = {"wake_word_head": str(tmp_path / "no_existe.npz")}
    assert cargar_detector(config, str(tmp_path / "tampoco.onnx"), 0.5, avisar=False) == (None, 0.5)


def test_cargar_detector_usa_la_cabeza_y_su_umbral(tmp_path, monkeypatch):
    import audio.wakeword_head as wh
    rng = np.random.default_rng(0)
    ruta = tmp_path / "cabeza.npz"
    guardar_cabeza(ruta, rng.normal(size=DIM_ENTRADA), np.ones(DIM_ENTRADA), np.zeros(DIM_ENTRADA), 0.0,
                   umbral=0.85, frames=3, frases=["bmo"])
    monkeypatch.setattr(wh, "crear_features", lambda: FeaturesFalsas())
    det, umbral = wh.cargar_detector({"wake_word_head": str(ruta)}, "nada.onnx", avisar=False)
    assert isinstance(det, wh.DetectorCabeza) and umbral == 0.85
    det2, umbral2 = wh.cargar_detector({"wake_word_head": str(ruta), "wake_word_threshold": 0.7}, "nada.onnx",
                                       avisar=False)
    assert det2 is not det and umbral2 == 0.7          # instancia nueva; el umbral de config manda
