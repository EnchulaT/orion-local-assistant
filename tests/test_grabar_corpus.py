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
