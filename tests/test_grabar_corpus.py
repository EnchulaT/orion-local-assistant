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


def test_frases_reales_tienen_la_distribucion_del_diseno():
    with open("benchmarks/corpus/frases.txt", encoding="utf-8") as f:
        frases = parsear_frases(f)
    tipos = [t for t, _ in frases]
    assert {t: tipos.count(t) for t in set(tipos)} == {"comando": 20, "pregunta": 15, "pausa": 10, "tv": 5}
