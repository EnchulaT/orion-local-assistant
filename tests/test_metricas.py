from benchmarks.metricas import calcular_wer as w


def test_normaliza():
    assert w("Abre Spotify.", "abre spotify") == 0.0


def test_borrado():
    assert w("pon música en youtube", "pon musica youtube") == 0.25


def test_vacios():
    assert w("", "") == 0.0 and w("", "hola") == 1.0
