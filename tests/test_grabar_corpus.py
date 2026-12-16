import pytest

from benchmarks.grabar_corpus import nombre_archivo, parsear_frases, texto_referencia


def test_parsea_ignora_comentarios_y_vacias():
    frases = parsear_frases(["# nota", "", "comando|abre spotify", "pausa|pon… algo"])
    assert frases == [("comando", "abre spotify"), ("pausa", "pon… algo")]


def test_tipo_invalido_o_sin_texto_falla():
    with pytest.raises(ValueError):
        parsear_frases(["gritar|hola"])
    with pytest.raises(ValueError):
        parsear_frases(["comando|"])


def test_texto_referencia_quita_pausas():
    assert texto_referencia("oye bmo…   dime la hora") == "oye bmo dime la hora"


def test_nombre_archivo():
    assert nombre_archivo(7, "tv") == "007_tv.wav"


def test_csv_incluye_sesion_y_conserva_filas_viejas(tmp_path):
    from benchmarks.grabar_corpus import escribir_csv, leer_csv
    ruta = tmp_path / "corpus.csv"
    escribir_csv(ruta, {
        "001_comando.wav": {"archivo": "001_comando.wav", "texto": "abre spotify", "tipo": "comando",
                            "sesion": "S1"},
        "002_pausa.wav": {"archivo": "002_pausa.wav", "texto": "pon algo", "tipo": "pausa"},
    })
    filas = leer_csv(ruta)
    assert filas["001_comando.wav"]["sesion"] == "S1"
    assert filas["002_pausa.wav"]["sesion"] == ""


def test_frases_reales_tienen_la_distribucion_del_diseno():
    with open("benchmarks/corpus/frases.txt", encoding="utf-8") as f:
        frases = parsear_frases(f)
    tipos = [t for t, _ in frases]
    assert {t: tipos.count(t) for t in set(tipos)} == {"comando": 20, "pregunta": 15, "pausa": 10, "tv": 5}


def test_quitar_dc_elimina_el_escalon_y_conserva_la_voz():
    import numpy as np
    from benchmarks.grabar_corpus import quitar_dc

    t = np.arange(16000) / 16000
    voz = (0.2 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
    dc = (0.45 * np.exp(-t / 0.15)).astype(np.float32)   # escalón que decae
    limpio = quitar_dc(voz + dc)
    assert abs(float(np.mean(limpio[:2000]))) < 0.015    # sin desfase al inicio (antes: 0.45)
    amp = float(np.sqrt(np.mean(limpio[8000:] ** 2)))
    assert abs(amp - 0.2 / np.sqrt(2)) < 0.01            # la señal de 200 Hz casi intacta


def test_quitar_dc_vacio_no_falla():
    import numpy as np
    from benchmarks.grabar_corpus import quitar_dc
    assert len(quitar_dc(np.zeros(0, np.float32))) == 0


def test_lista_parecidas():
    from benchmarks.grabar_wakeword import PARECIDAS_RIMA, lista_parecidas
    assert lista_parecidas("timo, cochino ,", 2) == [("timo", "vez 1 de 2"), ("timo", "vez 2 de 2"),
                                                     ("cochino", "vez 1 de 2"), ("cochino", "vez 2 de 2")]
    assert [t for t, _ in lista_parecidas(veces=1)] == PARECIDAS_RIMA


def test_estado_tanda_no_abre_microfono(tmp_path, capsys, monkeypatch):
    import wave
    from benchmarks import grabar_wakeword as grabar
    monkeypatch.setattr(grabar, "_sonido", lambda: pytest.fail("no debe abrir el micrófono"))
    ruta = tmp_path / "positivos" / "orion_50cm"
    ruta.mkdir(parents=True)
    with wave.open(str(ruta / "001.wav"), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        # Un pitido fuerte seguido de silencio no cuenta como voz suficiente.
        wav.writeframes(b"\xff\x7f" * 800 + bytes(30400))
    (ruta / "002.wav").write_bytes(b"")
    grabar.estado_tanda(tmp_path, "Orión")
    salida = capsys.readouterr().out
    assert "50cm: 1 WAV completos, 1 con pico inferior a 0.05, 1 por revisar" in salida
    assert "Total de WAV completos para «Orión»: 1" in salida
