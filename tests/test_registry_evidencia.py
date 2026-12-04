import pytest

from tools import registry


@pytest.fixture(autouse=True)
def registro_limpio(monkeypatch):
    """Cada test arranca con un registro vacío y no contamina al resto."""
    for nombre in ("_SCHEMAS", "_SHORTCUTS"):
        monkeypatch.setattr(registry, nombre, [])
    for nombre in ("_HANDLERS", "_ALIASES"):
        monkeypatch.setattr(registry, nombre, {})
    _registrar()


def _schema(nombre):
    return {"type": "function", "function": {"name": nombre}}


def _registrar():
    h = lambda args=None, context=None: "SAY::ok"  # noqa: E731
    registry.register_tool("abrir_spotify", _schema("abrir_spotify"), h, aliases=["spotify"],
                           phrases=["abre spotify", "reproduce música en spotify", "pon spotify"])
    registry.register_tool("open_youtube", _schema("open_youtube"), h,
                           phrases=["pon {query} en youtube", "abre youtube"])
    registry.register_tool("tv_encender", _schema("tv_encender"), h,
                           phrases=["prende la tele", "enciende el televisor"])
    registry.register_tool("search_web", _schema("search_web"), h)  # sin frases propias
    registry.register_tool("deep_research", _schema("deep_research"), h, patterns=[r"investiga\b"])


@pytest.mark.parametrize("texto", [
    "¿Qué es lo que se llama?",       # el LLM eligió abrir_spotify con esto (log real)
    "Dímela ahora.",
    "Abro un iballe.",
    "¿Qué me recomiendas cocinar hoy con arroz y huevo?",
    "PON, Bad Bunny, and YouTube.",   # 'pon' es un verbo genérico: no basta como evidencia
])
def test_spotify_sin_mencion_no_tiene_evidencia(texto):
    assert registry.tiene_evidencia("abrir_spotify", texto) is False


@pytest.mark.parametrize("texto", [
    "Ahora es Spotify.",              # Whisper oyó mal el verbo, pero dijiste Spotify
    "quiero escuchar música en Spotify",
    "SPOTIFY por favor",
])
def test_spotify_con_mencion_si_tiene_evidencia(texto):
    assert registry.tiene_evidencia("abrir_spotify", texto) is True


def test_youtube_garbled_pero_con_la_palabra_clave():
    assert registry.tiene_evidencia("open_youtube", "PON, Bad Bunny, and YouTube.") is True
    assert registry.tiene_evidencia("open_youtube", "Porque el cielo es azul.") is False


def test_tv_exige_nombre_del_aparato_no_solo_el_verbo():
    assert registry.tiene_evidencia("tv_encender", "prende la tele") is True
    assert registry.tiene_evidencia("tv_encender", "prende la luz del cuarto") is False


def test_tools_sin_frases_propias_no_se_bloquean():
    assert registry.tiene_evidencia("search_web", "cualquier cosa") is True
    assert registry.tiene_evidencia("deep_research", "cualquier cosa") is True   # solo tiene regex
    assert registry.tiene_evidencia("no_existe", "hola") is True                # execute_tool dirá INVALID


def test_alias_y_mayusculas():
    assert registry.tiene_evidencia("Spotify", "abre SPOTIFY") is True
    assert registry.tiene_evidencia("SPOTIFY", "hola qué tal") is False


def test_leer_llamada():
    from tools import leer_llamada
    assert leer_llamada({"function": {"name": "set_timer", "arguments": {"seconds": 60}}}) == ("set_timer", {"seconds": 60})
    assert leer_llamada({"function": {"name": "search_web", "arguments": '{"query": "clima"}'}}) == \
        ("search_web", {"query": "clima"})
    assert leer_llamada({"function": {"name": "get_time", "arguments": "no es json"}}) == ("get_time", {})
    assert leer_llamada({"function": {"name": "x", "arguments": "[1, 2]"}}) == ("x", {})
    assert leer_llamada({}) == ("", {})
