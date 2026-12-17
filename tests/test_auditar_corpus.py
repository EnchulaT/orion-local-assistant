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


def _plan_de_dos(tmp_path):
    (tmp_path / "orion.tsv").write_text("id\ttipo\tesperado\ttexto\n001\tcomando\tx\tabre spotify\n002\tpausa\ty\tpon… algo\n",
                                        encoding="utf-8")


def test_perfil_completo_se_coteja_con_el_plan_y_no_con_frases(tmp_path):
    _base(tmp_path, frases="comando|abre spotify\n")          # frases.txt solo cubre la primera
    _plan_de_dos(tmp_path)
    informe = auditar_corpus(tmp_path, total_esperado=2)
    assert informe["ok"], informe["errores"]
    assert any("solo cubre" in a for a in informe["advertencias"])
    assert informe["por_tipo"] == {"comando": 1, "pausa": 1}


def test_perfil_completo_detecta_referencia_distinta_del_plan(tmp_path):
    _base(tmp_path)
    (tmp_path / "orion.tsv").write_text("id\ttipo\tesperado\ttexto\n001\tcomando\tx\tabre youtube\n002\tpausa\ty\tpon… algo\n",
                                        encoding="utf-8")
    informe = auditar_corpus(tmp_path, total_esperado=2)
    assert any("distintas de orion.tsv" in e for e in informe["errores"])


def test_manifiesto_debe_describir_los_wav_y_sus_huellas(tmp_path):
    import json
    from benchmarks.particionar_corpus import huella_audio
    _base(tmp_path)
    ok = [{"archivo": n, "sesion": "s", "huella": huella_audio(tmp_path / n), "particion": "entrenamiento"}
          for n in ("001_comando.wav", "002_pausa.wav")]
    ruta = tmp_path / "particiones.json"
    ruta.write_text(json.dumps({"registros": ok}), encoding="utf-8")
    assert auditar_corpus(tmp_path, total_esperado=2)["manifiesto"]["errores"] == []
    ok[0]["huella"] = "sha256:otra"
    ruta.write_text(json.dumps({"registros": ok[:1]}), encoding="utf-8")
    errores = auditar_corpus(tmp_path, total_esperado=2)["manifiesto"]["errores"]
    assert any("sin registro" in e for e in errores) and any("audio cambiado" in e for e in errores)


def test_estrato_espontaneo_se_cuenta_aparte(tmp_path):
    _base(tmp_path)
    esp = tmp_path / "espontaneo"
    esp.mkdir()
    _wav(esp / "esp_001.wav")
    _wav(esp / "esp_002.wav")
    (esp / "espontaneo.csv").write_text("archivo,tema,literal,normalizado,sesion\n"
                                        "esp_001.wav,t,r,r,s\nesp_002.wav,t,abre youtube y busca algo,x,s\n"
                                        "esp_003.wav,t,hola que tal,x,s\n", encoding="utf-8")
    e = auditar_corpus(tmp_path, total_esperado=2)["espontaneo"]
    assert e == {"tomas": 3, "wav": 2, "sin_audio": ["esp_003.wav"], "formato_invalido": [],
                 "utilizables": 1, "descartadas": 2}


def test_reserva_que_repite_el_plan_se_advierte_sin_tocarla(tmp_path):
    _base(tmp_path)
    _plan_de_dos(tmp_path)
    reserva = "id\ttipo\tesperado\ttexto\nR01\tcomando\tx\tabre spotify\nR02\tcomando\tx\tfrase nueva\n"
    (tmp_path / "orion_reserva.tsv").write_text(reserva, encoding="utf-8")
    informe = auditar_corpus(tmp_path, total_esperado=2)
    assert any("reserva repite" in a and "R01" in a and "R02" not in a for a in informe["advertencias"])
    assert (tmp_path / "orion_reserva.tsv").read_text(encoding="utf-8") == reserva
