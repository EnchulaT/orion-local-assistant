"""llm/router.py: el router de tools (kNN de n-gramas, sin entrenamiento externo)."""
from llm import router

TOOLS = [
    {"type": "function", "function": {"name": "get_time", "description":
        'Get the current time. Use when the user says things like: "qué hora es", "dime la hora"'}},
    {"type": "function", "function": {"name": "set_timer", "description":
        'Set a countdown timer. Use when the user says things like: "pon un temporizador de 5 minutos"'}},
    {"type": "function", "function": {"name": "tv_subir_volumen", "description": "Raises the TV volume"}},
]
FEW_SHOT = [
    {"role": "user", "content": "¿Qué hora es?"},
    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "get_time", "arguments": {}}}]},
    {"role": "tool", "content": "Son las 9."},
    {"role": "assistant", "content": "Son las 9."},
    {"role": "user", "content": "Hola, ¿cómo estás?"},
    {"role": "assistant", "content": "¡Muy bien!"},
]


def test_frases_de_la_descripcion():
    assert router.frases_de_descripcion(TOOLS[0]["function"]["description"]) == ["qué hora es", "dime la hora"]
    assert router.frases_de_descripcion("Raises the TV volume") == []


def test_ejemplos_base_junta_descripciones_atajos_y_few_shots():
    ej = router.ejemplos_base(TOOLS, FEW_SHOT, atajos=[("tv_subir_volumen", "sube el volumen de la tele")])
    assert ("dime la hora", "get_time") in ej
    assert ("sube el volumen de la tele", "tv_subir_volumen") in ej
    assert ("¿Qué hora es?", "get_time") in ej
    assert ("Hola, ¿cómo estás?", None) in ej          # charla: clase «sin tool»
    assert any(t == "tv_subir_volumen" and "tv subir volumen" in x for x, t in ej)  # el nombre cuenta


def test_rankea_y_aguanta_errores_del_stt():
    r = router.Router(router.ejemplos_base(TOOLS, FEW_SHOT, atajos=[("tv_subir_volumen", "sube el volumen de la tele")]))
    assert r.ordenar("dime la horaa por fa")[0][0] == "get_time"
    assert r.ordenar("ponme un temporisador de diez minutos")[0][0] == "set_timer"
    assert r.ordenar("hola como estas")[0][0] is None
    top = [t for t, _ in r.ordenar("subele el volumen al tv", k=3)]
    assert top[0] == "tv_subir_volumen" and len(top) == 3


def test_huecos_de_los_atajos_no_estorban():
    assert router.limpiar_atajo("pon {consulta} en youtube") == "pon algo en youtube"


def test_ejemplos_de_log():
    lineas = [
        "Heard (Nemotron): 'Pon un temporizador de un minuto'\n",
        "[SHORTCUT] set_timer {'minutos': 1}\n",
        "ACTION: set_timer -> set_timer\n",
        "[LAT] {}\n",
        "Heard (Nemotron): 'Subele a la tele'\n",
        "ACTION: tv_subir_volumen -> tv_subir_volumen\n",
        "[LAT] {}\n",
        "Heard (Nemotron): 'No, eso no'\n",
        "[PIPER SPEAKING] 'Perdón'\n",
        "[LAT] {}\n",
        "Heard: '¿Cómo estás?'\n",
        "[LAT] {}\n",
        "Heard: 'Prende la tele y abre Netflix'\n",
        "[SHORTCUT] 2 órdenes: [('tv_encender', {}), ('tv_abrir_app', {'app': 'Netflix'})]\n",
        "ACTION: tv_encender -> tv_encender\n",
        "[LAT] {}\n",
    ]
    turnos = router.turnos_de_log(lineas)
    assert [(t.texto, t.tool, t.ruta) for t in turnos] == [
        ("Pon un temporizador de un minuto", "set_timer", "atajo"),
        ("Subele a la tele", "tv_subir_volumen", "llm"),
        ("No, eso no", None, "charla"),
        ("¿Cómo estás?", None, "charla"),
        ("Prende la tele y abre Netflix", None, "varias"),
    ]
    # Aprende de los atajos (seguros) y de las llamadas del LLM que no fueron corregidas.
    # «Subele a la tele» va seguida de «No, eso no»: no se aprende. La charla tampoco (mucho ruido de STT).
    assert router.ejemplos_aprendidos(turnos) == [("Pon un temporizador de un minuto", "set_timer")]


def test_router_fg_lee_la_llamada_y_los_argumentos():
    from llm import router_fg
    assert router_fg.leer_salida("<start_function_call>call:set_timer{label:<escape>pasta, ya<escape>,seconds:300}"
                                 "<end_function_call>") == ("set_timer", {"label": "pasta, ya", "seconds": 300})
    assert router_fg.leer_salida("call:get_time{}") == ("get_time", {})
    assert router_fg.leer_salida("sin_tool") == (None, {})


def test_router_fg_prompt_como_en_el_entrenamiento():
    from llm import router_fg
    assert router_fg.prompt("SIS", "hola") == ("<start_of_turn>developer\nSIS<end_of_turn>\n"
                                               "<start_of_turn>user\nhola<end_of_turn>\n<start_of_turn>model\n")


def test_corregir_args_numeros_por_reglas():
    from llm.router_fg import corregir_args
    assert corregir_args("set_timer", {"seconds": 900}, "un temporizador de diez minutos") == {"seconds": 600}
    assert corregir_args("tv_fijar_volumen", {"nivel": 30}, "Pon el volumen en cero") == {"nivel": 0}
    assert corregir_args("tv_subir_volumen", {"cantidad": 3}, "súbele el volumen a la tele") == {}
    assert corregir_args("tv_bajar_volumen", {}, "baja el volumen cinco") == {"cantidad": 5}


def test_corregir_args_no_inventa_textos():
    from llm.router_fg import corregir_args
    assert corregir_args("search_web", {"query": "Bartholomew Renfrew"},
                         "Busca en internet quién es Baltazar Renfrew") == {"query": "quién es Baltazar Renfrew"}
    assert corregir_args("search_web", {"query": "qué es el horizonte de sucesos"},
                         "Buscan Internet qué es el horizonte de sucesos") == {"query": "qué es el horizonte de sucesos"}
    assert corregir_args("crear_recordatorio", {"texto": "x"}, "Recuérdame tomar agua en diez minutos") == \
        {"texto": "Recuérdame tomar agua en diez minutos"}
    assert corregir_args("clima", {"lugar": "Cariacica"}, "el clima en Cali") == {"texto": "el clima en Cali"}
    assert corregir_args("abrir_app", {"app": "discord"}, "abre discord por fa") == {"app": "discord"}
