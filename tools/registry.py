"""Registro y despachador de herramientas para el agente.

Cada tool viaja con TODO lo que necesita:
  - su schema (lo que ve el LLM),
  - su handler (lo que se ejecuta),
  - sus alias (nombres alternativos que el LLM puede inventar),
  - sus frases-atajo (``phrases``/``patterns``): cómo detectar la petición
    SIN pasar por el LLM, porque los modelos de 1-3B no siempre eligen bien
    el tool solos.

agent.py ya no sabe nada de tools concretos: solo pregunta
``match_shortcut(texto)`` y habla lo que devuelva el handler (ver el
prefijo ``SAY::`` en agent.py).
"""
import json
import re
import unicodedata

_SCHEMAS = []
_HANDLERS = {}
_ALIASES = {}
_FRASE_ENTERA = set()   # tools que no se parten en match_varios (ver register_tool)
_SHORTCUTS = []   # [{"tool", "regex", "source", "text_arg", "flag", "folded"}]

# Placeholders de frases: "pon {consulta} en spotify" -> grupo `consulta`.
_PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")
_STRIP_CHARS = " .,;:!?¿¡\"'"


# ---------------------------------------------------------------------------
# Normalización: minúsculas y sin tildes, SIEMPRE 1 carácter -> 1 carácter,
# para poder usar las posiciones del match sobre el texto original (así
# "canción" no se convierte en "cancion" al extraer el argumento).
# ---------------------------------------------------------------------------
def _fold(text):
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)[:1] or ch
        out.append(base.lower()[:1] or base)
    return "".join(out)


def _literal_to_regex(chunk):
    """Texto literal de una frase -> regex (espacios flexibles, sin tildes)."""
    if not chunk:
        return ""
    tokens = chunk.split()
    body = r"\s+".join(re.escape(t) for t in tokens)
    if not tokens:                      # solo espacios entre dos huecos
        return r"\s+"
    if chunk[0].isspace():
        body = r"\s+" + body
    if chunk[-1].isspace():
        body = body + r"\s+"
    return body


def phrase_to_regex(phrase):
    """Convierte 'pon {consulta} en spotify' en un regex compilado.

    - Se compara contra el texto sin tildes y en minúsculas.
    - Cada {hueco} captura lo que haya en esa posición (el último, todo el
      resto de la frase).
    - Los bordes de palabra evitan que 'abre' dispare dentro de otra palabra.
    """
    folded = _fold(phrase).strip()
    parts = []
    pos = 0
    matches = list(_PLACEHOLDER_RE.finditer(folded))
    for i, m in enumerate(matches):
        parts.append(_literal_to_regex(folded[pos:m.start()]))
        is_last_piece = (i == len(matches) - 1) and not folded[m.end():].strip()
        quant = ".+" if is_last_piece else ".+?"
        parts.append(f"(?P<{m.group(1)}>{quant})")
        pos = m.end()
    parts.append(_literal_to_regex(folded[pos:]))
    return re.compile(r"(?<!\w)" + "".join(parts) + r"(?!\w)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def register_tool(name, schema, handler=None, aliases=None,
                  phrases=None, patterns=None, text_arg=None, config_flag=None, frase_entera=False):
    """Registra una herramienta.

    name, schema, handler, aliases: igual que siempre (compatible hacia atrás).

    phrases: frases-atajo amigables, p. ej. ["abre univalle", "pon {consulta} en youtube"].
        Los {huecos} se pasan al handler como argumentos con ese nombre.
    patterns: regex crudos (avanzado). Se prueban contra el texto ORIGINAL,
        con IGNORECASE. Los grupos con nombre pasan como argumentos; si no
        hay grupos y se indica ``text_arg``, se pasa la frase completa ahí.
    text_arg: nombre del argumento que recibe la frase completa.
    frase_entera: el tool responde a TODA la frase (ver_pantalla: «mira mi pantalla y ayúdame a
        buscar el chat con mi mamá» es una sola pregunta): match_varios no la parte.
    config_flag: si se indica, el atajo solo está activo mientras esa llave de
        config.json sea verdadera (p. ej. "deep_research_enabled").
    """
    # Re-registrar con el mismo nombre reemplaza (no duplica el schema en TOOLS).
    fn_name = (schema or {}).get("function", {}).get("name", name)
    for i, existing in enumerate(_SCHEMAS):
        if existing.get("function", {}).get("name") == fn_name:
            print(f"[TOOLS] '{fn_name}' ya estaba registrado: se reemplaza.", flush=True)
            _SCHEMAS[i] = schema
            _SHORTCUTS[:] = [s for s in _SHORTCUTS if s["tool"] != name]
            break
    else:
        _SCHEMAS.append(schema)
    if frase_entera:
        _FRASE_ENTERA.add(name)
    else:
        _FRASE_ENTERA.discard(name)

    if handler:
        _HANDLERS[name] = handler
    if aliases:
        for alias in aliases:
            _ALIASES[alias.lower().strip()] = name

    for phrase in (phrases or []):
        _SHORTCUTS.append({
            "tool": name, "regex": phrase_to_regex(phrase), "source": phrase,
            "text_arg": None, "flag": config_flag, "folded": True,
        })
    for pattern in (patterns or []):
        _SHORTCUTS.append({
            "tool": name, "regex": re.compile(pattern, re.IGNORECASE), "source": pattern,
            "text_arg": text_arg, "flag": config_flag, "folded": False,
        })


def get_tools():
    """Devuelve la lista de schemas de todas las herramientas registradas (compatible con Ollama)."""
    return list(_SCHEMAS)


def get_aliases():
    """Devuelve el diccionario de alias."""
    return dict(_ALIASES)


def get_shortcuts():
    """Lista (solo lectura) de atajos: [(tool, fuente, flag)]. Útil para check_tools.py."""
    return [(s["tool"], s["source"], s["flag"]) for s in _SHORTCUTS]


# «prende la tele y abre youtube», «abre spotify, luego sube el volumen de la tele».
_CONECTORES_RE = re.compile(
    r"\s*(?:,\s*)?(?:\by\s+(?:luego|despu[eé]s|tambi[eé]n)\b|\by\b|\bluego\b|\bdespu[eé]s\b|;)\s*",
    re.IGNORECASE)


_TELE_RE = re.compile(r"\b(?:tele|televisor|tv|televisi[oó]n)\b", re.IGNORECASE)


def match_varios(text, config=None):
    """Varias órdenes en una frase. Devuelve [(tool, args), ...] solo si la frase se parte en 2 o más
    pedazos y CADA pedazo es un atajo; si no, None (y se usa match_shortcut con la frase entera).
    Así «busca perros y gatos» sigue siendo una sola búsqueda («gatos» solo no es un atajo)."""
    if not text:
        return None
    pedazos = [p.strip(_STRIP_CHARS) for p in _CONECTORES_RE.split(text)]
    pedazos = [p for p in pedazos if p]
    if len(pedazos) < 2:
        return None
    acciones, en_la_tele = [], False
    for p in pedazos:
        # «prende la tele y abre youtube»: el segundo pedazo hereda «en la tele» si así existe un atajo.
        accion = (en_la_tele and match_shortcut(f"{p} en la tele", config)) or match_shortcut(p, config)
        if not accion or accion[0] in _FRASE_ENTERA:
            return None
        acciones.append(accion)
        en_la_tele = en_la_tele or bool(_TELE_RE.search(p))
    return acciones


_ABRO_INICIAL = re.compile(r"^(\W*)([Aa]br(?:o|es))\b")


def _corregir_stt(text):
    """Nemotron transcribe «abre» como «Abro» o «Abres» al empezar la frase. Solo al principio y con la
    misma longitud («Abres» → «Abre »), para que las posiciones sigan sirviendo."""
    def cambiar(m):
        verbo = ("Abre" if m.group(2)[0] == "A" else "abre").ljust(len(m.group(2)))
        return m.group(1) + verbo
    return _ABRO_INICIAL.sub(cambiar, text, count=1)


def match_shortcut(text, config=None):
    """Busca si `text` dispara el atajo de algún tool registrado.

    Devuelve (nombre_tool, args) o None. Respeta ``config_flag`` de cada tool.
    Si varios atajos coinciden, gana el MÁS ESPECÍFICO (el que tiene más texto
    literal y menos {huecos}); en empate, el primero registrado. Así
    "abre youtube en la tele" gana a "abre youtube" sin importar el orden de carga.
    """
    if not text or not text.strip():
        return None
    config = config or {}
    text = _corregir_stt(text)
    folded_text = _fold(text)

    best = None  # (clave_de_especificidad, tool, args)
    for idx, sc in enumerate(_SHORTCUTS):
        if sc["flag"] and not config.get(sc["flag"], True):
            continue
        haystack = folded_text if sc["folded"] else text
        m = sc["regex"].search(haystack)
        if not m:
            continue

        args = {}
        captured = 0
        for gname in sc["regex"].groupindex:
            start, end = m.span(gname)
            if start < 0:
                continue
            captured += end - start
            value = text[start:end].strip(_STRIP_CHARS)
            if value:
                args[gname] = value
        # Hueco vacío (p. ej. "pon   en youtube") -> no cuenta como coincidencia.
        if sc["regex"].groupindex and not args:
            continue
        if not sc["regex"].groupindex and sc["text_arg"]:
            args[sc["text_arg"]] = text.strip()

        total = m.end() - m.start()
        key = (total - captured, total, -idx)
        if best is None or key > best[0]:
            best = (key, sc["tool"], args)
    return (best[1], best[2]) if best else None


# Palabras que NO prueban la intención de una herramienta concreta: artículos,
# preposiciones, muletillas y los verbos genéricos que comparten casi todas.
_PALABRAS_NEUTRAS = frozenset({
    "el", "la", "los", "las", "un", "una", "de", "del", "en", "a", "al", "por", "favor",
    "porfavor", "y", "o", "con", "para", "que", "me", "te", "se", "lo", "mi", "tu", "es",
    "on", "the", "and", "to",
    "pon", "ponme", "abre", "abrir", "open", "play", "reproduce", "reproduceme", "toca",
    "tocame", "busca", "buscar", "buscame", "prende", "enciende", "apaga", "sube", "baja",
    "pagina",
})
_PALABRA_RE = re.compile(r"[a-z0-9]+")


def _palabras(texto):
    return set(_PALABRA_RE.findall(_fold(texto or "")))


def vocabulario_de(tool_name):
    """Palabras propias de una herramienta, sacadas de sus frases-atajo amigables
    (sin {huecos}, sin verbos genéricos). Vacío si no tiene frases propias."""
    canonical = _ALIASES.get((tool_name or "").lower().strip(), (tool_name or "").lower().strip())
    vocab = set()
    for sc in _SHORTCUTS:
        if sc["tool"] == canonical and sc["folded"]:
            vocab |= _palabras(_PLACEHOLDER_RE.sub(" ", sc["source"]))
    return vocab - _PALABRAS_NEUTRAS


def tiene_evidencia(tool_name, texto):
    """¿Lo que dijo el usuario menciona algo propio de esta herramienta?

    Sirve para no ejecutar acciones con efectos (abrir apps, TV...) cuando el LLM
    las elige a partir de una transcripción sin relación (modelos de 1-3B eligen un
    tool aunque no venga al caso). Las herramientas sin frases propias (búsqueda web,
    calculadora...) no se restringen: no hay vocabulario con el cual comparar."""
    vocab = vocabulario_de(tool_name)
    if not vocab:
        return True
    return bool(vocab & _palabras(texto))


def nombre_canonico(tool_name):
    """Nombre registrado de una herramienta a partir de su nombre o un alias ('timer' -> 'set_timer')."""
    crudo = (tool_name or "").lower().strip()
    return _ALIASES.get(crudo, crudo)


def execute_tool(tool_name, args=None, context=None):
    """Despacha una llamada a herramienta por nombre o alias.
    
    tool_name: nombre de la función (ej. 'search_web' o alias 'google').
    args: dict de argumentos ya parseados (ej. {'query': '...'}).
    context: contexto opcional (ej. referencia a la instancia del agente / GUI).
    """
    args = args or {}
    raw_action = (tool_name or "").lower().strip()
    canonical_name = _ALIASES.get(raw_action, raw_action)

    print(f"ACTION: {raw_action} -> {canonical_name}", flush=True)

    handler = _HANDLERS.get(canonical_name)
    if not handler:
        return "INVALID_ACTION"

    return handler(args, context=context)


def leer_llamada(call):
    """(nombre, args) de un tool call de Ollama. Los argumentos pueden venir como dict o como texto
    JSON según el modelo; si no se entienden, se ejecuta sin argumentos."""
    fn = call.get("function") or {}
    args = fn.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    return fn.get("name") or "", args if isinstance(args, dict) else {}
