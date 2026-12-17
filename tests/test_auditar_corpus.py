"""C01: auditoría del corpus con WAV sintéticos; no depende de la voz del usuario."""
import wave

from benchmarks.auditar_corpus import auditar_corpus


def _wav(ruta, relleno=1, cuadros=1600, tasa=16000, canales=1, ancho=2):
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(ancho)
        w.setframerate(tasa)
        w.writeframes(bytes([relleno]) * (cuadros * canales * ancho))


def _base(tmp_path, **cambios):
    filas = cambios.get("filas", [
        {"archivo": "001_comando.wav", "texto": "abre spotify", "tipo": "comando"},
        {"archivo": "002_pausa.wav", "texto": "pon algo", "tipo": "pausa"},
    ])
    frases = cambios.get("frases", "comando|abre spotify\npausa|pon… algo\n")
    _wav(tmp_path / "001_comando.wav", relleno=1, cuadros=1600, tasa=cambios.get("tasa", 16000))
    _wav(tmp_path / "002_pausa.wav", relleno=2, cuadros=3200)
    with open(tmp_path / "corpus.csv", "w", encoding="utf-8", newline="") as f:
        import csv
        w = csv.DictWriter(f, fieldnames=["archivo", "texto", "tipo"])
        w.writeheader()
        w.writerows(filas)
    (tmp_path / "frases.txt").write_text(frases, encoding="utf-8")


def test_audita_formato_referencias_y_no_modifica(tmp_path):
    _base(tmp_path)
    antes = {p.name: p.read_bytes() for p in tmp_path.glob("*.wav")}
    informe = auditar_corpus(tmp_path, total_esperado=2,
                             tipos_esperados={"comando": 1, "pausa": 1})
    assert informe["ok"] and informe["archivos_wav"] == 2 and informe["legibles"] == 2
    assert informe["tasas"] == {"16000": 2} and informe["canales"] == {"1": 2}
    assert informe["anchos_muestra"] == {"2": 2}
    assert informe["duracion_total_s"] == 0.3
    assert informe["errores"] == []
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.wav")} == antes


def test_detecta_referencia_distinta_de_frases(tmp_path):
    _base(tmp_path, filas=[
        {"archivo": "001_comando.wav", "texto": "abre spotify", "tipo": "comando"},
        {"archivo": "002_pausa.wav", "texto": "otra cosa", "tipo": "pausa"},
    ])
    informe = auditar_corpus(tmp_path, total_esperado=2,
                             tipos_esperados={"comando": 1, "pausa": 1})
    assert not informe["ok"] and "002_pausa.wav" in informe["referencias_distintas"]


def test_detecta_tasa_fuera_de_formato(tmp_path):
    _base(tmp_path, tasa=8000)
    informe = auditar_corpus(tmp_path, total_esperado=2,
                             tipos_esperados={"comando": 1, "pausa": 1})
    assert not informe["ok"] and informe["tasas"]["8000"] == 1


def test_detecta_duplicado_de_audio(tmp_path):
    _base(tmp_path)
    _wav(tmp_path / "002_pausa.wav", relleno=1, cuadros=1600)
    informe = auditar_corpus(tmp_path, total_esperado=2,
                             tipos_esperados={"comando": 1, "pausa": 1})
    assert not informe["ok"]
    assert informe["huellas_audio_duplicadas"] == [["001_comando.wav", "002_pausa.wav"]]


def test_detecta_faltante_sobrante_e_ilegible(tmp_path):
    _base(tmp_path)
    (tmp_path / "002_pausa.wav").unlink()
    (tmp_path / "003_comando.wav").write_bytes(b"no es un wav")
    informe = auditar_corpus(tmp_path, total_esperado=2,
                             tipos_esperados={"comando": 1, "pausa": 1})
    assert not informe["ok"]
    assert informe["faltantes"] == ["002_pausa.wav"]
    assert "003_comando.wav" in informe["sobrantes"]
    assert informe["ilegibles"] and informe["ilegibles"][0]["archivo"] == "003_comando.wav"


def test_cli_acepta_un_total_esperado_distinto(tmp_path, capsys):
    from benchmarks import auditar_corpus as ac
    assert ac.main(["--directorio", str(tmp_path), "--total", "0"]) in (0, 1)
    assert "WAV: 0" in capsys.readouterr().out
