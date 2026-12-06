from voz_bmo.examen_metricas import numeros_a_palabras, wer_examen, es_frase_corta, puntaje


def test_numeros():
    assert numeros_a_palabras("La raíz de 144 es 12.") == "La raíz de ciento cuarenta y cuatro es doce."
    assert numeros_a_palabras("terminó 2 a 1") == "terminó dos a uno"
    assert numeros_a_palabras("a las 3 de la tarde") == "a las tres de la tarde"
    assert numeros_a_palabras("100 y 21") == "cien y veintiuno"
    assert numeros_a_palabras("500, 16 y 999") == "quinientos, dieciséis y novecientos noventa y nueve"


def test_wer_ignora_cifras():
    assert wer_examen("Son las nueve y media.", "Son las 9 y media.") == 0.0
    assert wer_examen("Hola, soy Bimo.", "Hola, soy BMO.") == 0.0


def test_frase_corta():
    assert es_frase_corta("¡Listo!") and not es_frase_corta("Abriendo YouTube en la tele.")


def test_puntaje_ordena():
    assert puntaje(0.0, 0.76) > puntaje(0.3, 0.80)


def test_frases_del_examen_sin_cifras_ni_repetidas():
    frases = open("voz_bmo/examen_frases.txt", encoding="utf-8").read().splitlines()
    assert len(frases) == 40 and len(set(frases)) == 40
    assert not any(c.isdigit() for f in frases for c in f)


def test_coinciden():
    from voz_bmo.autorevisar import coinciden
    assert coinciden("¿Quieres jugar videojuegos?", "quieres jugar videojuegos")
    assert coinciden("Son las 9 y media", "son las nueve y media")
    assert not coinciden("Hola Finn", "hola fin")      # < 3 palabras
    assert not coinciden("vamos a la playa hoy", "vamos a la plaza hoy")
    assert not coinciden("", "")
    assert not coinciden(None, "algo de texto aquí")


def test_mezcla_repite_reales_y_suma_sinteticas(tmp_path, monkeypatch):
    from voz_bmo import exportar
    (tmp_path / "dataset" / "wavs").mkdir(parents=True)
    (tmp_path / "sint" / "wavs").mkdir(parents=True)
    for c in ("a", "b"):
        (tmp_path / "dataset" / "wavs" / f"{c}.wav").write_bytes(b"x")
    (tmp_path / "sint" / "wavs" / "s_00001.wav").write_bytes(b"x")
    (tmp_path / "sint" / "metadata.csv").write_text("s_00001.wav|Hola amigo\nfalta.wav|No existe\n", encoding="utf-8")
    monkeypatch.setattr(exportar, "DATASET", tmp_path / "dataset")
    monkeypatch.setattr(exportar, "SINTETICAS", tmp_path / "sint")
    sint = exportar.leer_sinteticas(tmp_path / "sint")
    assert sint == [("s_00001.wav", "Hola amigo")]
    n = exportar.armar_mezcla([("a", "Uno dos", 1.0), ("b", "Tres", 1.0)], sint, tmp_path / "mezcla")
    meta = (tmp_path / "mezcla" / "metadata.csv").read_text(encoding="utf-8").splitlines()
    assert n == 5 and meta.count("a.wav|Uno dos") == 2 and "s_00001.wav|Hola amigo" in meta
    assert sorted(p.name for p in (tmp_path / "mezcla" / "wavs").iterdir()) == ["a.wav", "b.wav", "s_00001.wav"]


def test_frases_sinteticas():
    from voz_bmo.sinteticas.frases import armar
    fs = armar(200)
    assert len(fs) == len(set(fs)) and len(fs) >= 150
    assert not any(any(c.isdigit() for c in f) for f in fs)
    examen = set(open("voz_bmo/examen_frases.txt", encoding="utf-8").read().splitlines())
    assert not examen & set(fs)


def test_heredar_desfase_e_iou():
    import numpy as np
    from voz_bmo.heredar_revision import SR_ENV, desfase, iou, decidir
    rng = np.random.default_rng(0)
    viejo = rng.standard_normal(SR_ENV * 120)
    nuevo = np.concatenate([rng.standard_normal(int(SR_ENV * 2.5)), viejo])[:len(viejo)]
    d, corr = desfase(viejo, nuevo, max_s=10)
    assert abs(d - 2.5) <= 0.02 and corr > 0.9
    assert iou((0, 2), (1, 3)) == 1 / 3
    ok = {"estado": "ok", "texto": "Hola Finn, ¿cómo estás?"}
    assert decidir(ok, 0.9, "Hola Finn, ¿cómo estás?") == {"estado": "ok", "texto": "Hola Finn, ¿cómo estás?"}
    assert decidir(ok, 0.6, "Hola Finn, ¿cómo estás?") is None
    assert decidir(ok, 0.9, "otra cosa completamente distinta aquí") is None
    assert decidir({"estado": "descartado", "texto": "x"}, 0.55, "y")["estado"] == "descartado"


def test_heredar_ubicar_clip():
    import numpy as np
    from voz_bmo.heredar_revision import SR_ENV, ubicar
    e = np.random.default_rng(1).standard_normal(SR_ENV * 60)
    assert ubicar(e[1234:1234 + 250], e) == 12.34
    assert ubicar(np.random.default_rng(2).standard_normal(250), e) is None
