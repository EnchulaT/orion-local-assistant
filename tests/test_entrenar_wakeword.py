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
