from llm.modelos import aviso_modelo_ausente, es_modelo_ausente, modelo_instalado


def test_modelo_instalado():
    instalados = ["moondream:latest", "granite4.1:3b"]
    assert modelo_instalado("moondream", instalados)
    assert modelo_instalado("moondream:latest", instalados)
    assert modelo_instalado("granite4.1:3b", instalados)
    assert not modelo_instalado("granite4.1:8b", instalados)
    assert not modelo_instalado("llava", instalados)


def test_es_modelo_ausente():
    assert es_modelo_ausente(Exception("model 'moondream' not found"))
    assert not es_modelo_ausente(Exception("connection refused"))


def test_aviso_nombra_el_modelo():
    assert "moondream" in aviso_modelo_ausente("moondream")
