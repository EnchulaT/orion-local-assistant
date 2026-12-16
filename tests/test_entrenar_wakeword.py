import json
import sys
import types
import wave
from pathlib import Path

import numpy as np

import benchmarks.entrenar_wakeword as ew


def test_destino_activacion():
    assert ew.destino_activacion("b", "x.wav") == (Path("positivos/bmo"), "act_x.wav")
    assert ew.destino_activacion("o", "x.wav") == (Path("positivos/oye_bmo"), "act_x.wav")
    assert ew.destino_activacion("n", "x.wav") == (Path("falsas"), "x.wav")
    assert ew.destino_activacion("d", "x.wav") == (Path("dudosas"), "x.wav")
    assert ew.destino_activacion("", "x.wav") is None


def _wav(ruta, nivel):
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.sin(np.arange(16000) / 5) * nivel * 32767).astype(np.int16).tobytes())


def test_revisar_activaciones_mueve_y_marca(tmp_path, monkeypatch):
    act = tmp_path / "activaciones"
    act.mkdir()
    for n in ("a.wav", "b.wav", "c.wav", "d.wav"):
        _wav(act / n, 0.3)
    monkeypatch.setattr(ew, "DIR_WAKE", tmp_path)
    monkeypatch.setattr(ew, "MANUAL", tmp_path / "etiquetas_manual.json")
    reproducidos = []
    monkeypatch.setitem(sys.modules, "sounddevice",
                        types.SimpleNamespace(play=lambda x, sr, blocking: reproducidos.append(float(abs(x).max()))))
    respuestas = iter(["", "+", "b", "n", "x", "d", "q"])  # a: repite y sube volumen; c: tecla inválida
    monkeypatch.setattr("builtins.input", lambda _: next(respuestas))
    ew.revisar_activaciones()
    assert (tmp_path / "positivos/bmo/act_a.wav").exists()
    assert (tmp_path / "falsas/b.wav").exists()
    assert (tmp_path / "dudosas/c.wav").exists()
    assert (act / "d.wav").exists()  # q: se queda para la próxima
    assert json.loads((tmp_path / "etiquetas_manual.json").read_text()) == {"bmo/act_a.wav": True}
    assert reproducidos[2] > reproducidos[0]  # «+» lo reproduce más fuerte


def test_falsas_por_hora():
    assert ew.falsas_por_hora(3, 60) == 3.0
    assert ew.falsas_por_hora(1, 30) == 2.0
    assert ew.falsas_por_hora(0, 0) is None


def test_clips_ambiente_incluye_el_largo(tmp_path, monkeypatch):
    monkeypatch.setattr(ew, "DIR_WAKE", tmp_path)
    (tmp_path / "ambiente").mkdir()
    (tmp_path / "ambiente_largo").mkdir()
    for n in ("b.wav", "a.wav"):
        (tmp_path / "ambiente" / n).write_bytes(b"")
    for n in ("001.wav", "000.wav"):
        (tmp_path / "ambiente_largo" / n).write_bytes(b"")
    nombres = [c.parent.name + "/" + c.name for c in ew.clips_ambiente(tmp_path)]
    assert nombres == ["ambiente/a.wav", "ambiente/b.wav", "ambiente_largo/000.wav", "ambiente_largo/001.wav"]


def test_clips_ambiente_sin_carpeta_largo(tmp_path):
    (tmp_path / "ambiente").mkdir()
    (tmp_path / "ambiente" / "a.wav").write_bytes(b"")
    assert [c.name for c in ew.clips_ambiente(tmp_path)] == ["a.wav"]


def test_cv_despues_guarda_candidato_antes_de_validar_en_serie(tmp_path, monkeypatch):
    from audio.wakeword_head import CabezaWakeWord

    carpeta = tmp_path / "positivos/orion_3m"
    carpeta.mkdir(parents=True)
    _wav(carpeta / "001.wav", 0.25)
    modelo = tmp_path / "orion.npz"
    informe = tmp_path / "cv.md"
    datos = [dict(tipo="pos", X=np.array([[0., 1.], [1., 0.]]), y=np.array([0, 1]))]
    monkeypatch.setattr(ew, "DIR_WAKE", tmp_path)
    monkeypatch.setattr(ew, "crear_features", lambda: None)
    monkeypatch.setattr(ew, "reunir_datos", lambda *_: (datos, [], ["orion_3m"]))

    def validar(datos, C, paralelo, **opciones):
        assert not paralelo
        assert CabezaWakeWord.cargar(modelo).meta["positivos"] == 1
        return {}

    monkeypatch.setattr(ew, "validacion_cruzada", validar)
    monkeypatch.setattr(sys, "argv", ["entrenar", "--palabra", "orion", "--cv-despues",
                                     "--cabeza", "lineal", "--salida", str(modelo), "--informe", str(informe)])
    assert ew.main() == 0
    assert "validación cruzada" in informe.read_text()


def test_solo_ambiente_excluye_otras_voces_y_corpus(tmp_path, monkeypatch):
    monkeypatch.setattr(ew, "DIR_WAKE", tmp_path)
    for carpeta in ("positivos/orion_3m", "positivos/oriel", "positivos/bmo", "falsas", "parecidas", "ambiente"):
        (tmp_path / carpeta).mkdir(parents=True)
        _wav(tmp_path / carpeta / "001.wav", 0.2)
    monkeypatch.setattr(ew, "negativos_del_corpus", lambda _: [tmp_path / "inexistente.wav"])
    leer = ew.leer_wav
    monkeypatch.setattr(ew, "leer_wav", lambda ruta: np.tile(leer(ruta), 2))
    monkeypatch.setattr(ew, "calcular", lambda *_: (
        np.zeros((1, 2)), np.zeros(1), np.zeros(1), np.zeros(1, bool)))
    datos, _, variantes = ew.reunir_datos(None, "orion", solo_ambiente=True)
    assert variantes == ["orion_3m"]
    assert [d["tipo"] for d in datos] == ["pos", "amb"]


def test_sin_pitido_usa_voz_baja_y_conserva_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(ew, "DIR_WAKE", tmp_path)
    voz = tmp_path / "positivos/orion_3m/001.wav"
    voz.parent.mkdir(parents=True)
    (tmp_path / "ambiente").mkdir()
    audio = np.zeros(32000, dtype="<i2")
    audio[:800] = 15000
    audio[8000:12800] = 260
    for ruta in [voz, tmp_path / "ambiente/001.wav"]:
        with wave.open(str(ruta), "wb") as archivo:
            archivo.setparams((1, 2, 16000, 0, "NONE", ""))
            archivo.writeframes(audio.tobytes())
    original = voz.read_bytes()
    def calcular(features, relleno, muestras, tramo):
        if tramo:
            np.testing.assert_array_equal(muestras, audio[3200:])
            np.testing.assert_allclose(tramo, (0.3, 0.6))
        return np.zeros((1, 2)), np.zeros(1), np.zeros(1), np.zeros(1, bool)
    monkeypatch.setattr(ew, "calcular", calcular)
    datos, descartados, _ = ew.reunir_datos(None, "orion", solo_ambiente=True, sin_pitido=True)
    assert not descartados and datos[0]["tipo"] == "pos"
    assert voz.read_bytes() == original
