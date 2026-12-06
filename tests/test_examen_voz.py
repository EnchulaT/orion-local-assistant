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
