from llm.llamadas_texto import llamada_en_texto

TOOLS = [
    {"function": {"name": "que_sabes_de_mi", "parameters": {"properties": {}, "required": []}}},
    {"function": {"name": "recordar", "parameters": {"properties": {"dato": {"type": "string"}}, "required": ["dato"]}}},
    {"function": {"name": "search_web", "parameters": {"properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]


def test_formas_vistas_en_vivo():
    assert llamada_en_texto("que_sabes_de_mi{}", TOOLS) == ("que_sabes_de_mi", {})
    assert llamada_en_texto("Que_sabes_de_mi{}", TOOLS) == ("que_sabes_de_mi", {})
    assert llamada_en_texto("que_sabes_de_mi {}", TOOLS) == ("que_sabes_de_mi", {})
    assert llamada_en_texto("recordar dato:mi color favorito es el azul", TOOLS) == (
        "recordar", {"dato": "mi color favorito es el azul"})
    assert llamada_en_texto('search_web{"query": "clima en Cali"}', TOOLS) == ("search_web", {"query": "clima en Cali"})


def test_texto_normal_no_es_llamada():
    assert llamada_en_texto("Recuerdo que te gusta el azul.", TOOLS) is None
    assert llamada_en_texto("Claro, puedo buscar en la web.", TOOLS) is None
    assert llamada_en_texto("search_web", TOOLS) is None           # pide query y no viene
    assert llamada_en_texto("abrir_netflix{}", TOOLS) is None     # no existe
    assert llamada_en_texto("", TOOLS) is None
