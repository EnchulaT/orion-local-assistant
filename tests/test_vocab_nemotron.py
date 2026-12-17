import os

import pytest

from audio import vocab_nemotron as vn

MODELO = "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11"
PIEZAS = {"▁sp": 1, "ot": 2, "if": 3, "y": 4, "▁b": 5, "ad": 6, "un": 7, "ny": 8, "▁ó": 9, "▁or": 10, "i": 11, "ón": 12, "▁": 13}


def test_c07_segmenta_con_las_menos_piezas_y_marca_inicio_de_palabra():
    assert vn.tokenizar_palabra("spotify", PIEZAS) == ["▁sp", "ot", "if", "y"]
    assert vn.tokenizar_palabra("Spotify", PIEZAS) == ["▁sp", "ot", "if", "y"]  # prueba la minúscula si la mayúscula no está


def test_c07_frase_de_varias_palabras_y_acentos():
    assert vn.tokenizar("bad bunny", PIEZAS) == ["▁b", "ad", "▁b", "un", "ny"]
    assert vn.tokenizar("orión", PIEZAS) == ["▁or", "i", "ón"]


def test_c07_termino_con_caracter_desconocido_devuelve_none():
    assert vn.tokenizar("zzz", PIEZAS) is None
    assert vn.tokenizar("", PIEZAS) is None


def test_c07_archivo_de_palabras_clave_con_puntaje_y_rechazos(tmp_path):
    ruta = tmp_path / "hw.txt"
    aceptadas, rechazadas = vn.escribir_palabras_clave(["spotify", "zzz", "bad bunny"], PIEZAS, ruta, puntaje=2.5)
    assert aceptadas == ["spotify", "bad bunny"] and rechazadas == ["zzz"]
    assert ruta.read_text(encoding="utf-8").splitlines() == ["▁sp ot if y :2.5", "▁b ad ▁b un ny :2.5"]


def test_c07_lista_vacia_no_escribe_archivo(tmp_path):
    ruta = tmp_path / "hw.txt"
    assert vn.escribir_palabras_clave([], PIEZAS, ruta) == ([], [])
    assert not ruta.exists()


@pytest.mark.skipif(not os.path.exists(MODELO + "/tokens.txt"), reason="falta el modelo de Nemotron")
def test_c07_los_terminos_personales_se_tokenizan_con_el_vocabulario_real():
    piezas = vn.cargar_piezas(MODELO + "/tokens.txt")
    for t in ["Spotify", "Bad Bunny", "Kendrick Lamar", "Orión", "Hyprland", "Omarchy", "Jellyfin"]:
        assert vn.tokenizar(t, piezas), t


@pytest.mark.skipif(not os.path.exists(MODELO + "/tokens.txt"), reason="falta el modelo de Nemotron")
def test_c07_sherpa_acepta_las_palabras_y_corrige_con_beam(tmp_path):
    import sherpa_onnx
    from audio.stt_nemotron import leer_wav_mono
    wav = "benchmarks/corpus/001_comando.wav"
    if not os.path.exists(wav):
        pytest.skip("falta el corpus")
    piezas = vn.cargar_piezas(MODELO + "/tokens.txt")
    ruta = tmp_path / "hw.txt"
    vn.escribir_palabras_clave(["abre"], piezas, ruta, puntaje=3.0)
    texto = vn.transcribir_con_palabras(MODELO, wav, ruta)
    assert "abre" in texto.lower()
