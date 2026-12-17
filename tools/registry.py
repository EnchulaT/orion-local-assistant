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
    frase_entera: el tool responde a TODA la frase (p. ej. «mira mi pantalla y ayúdame a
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


_TELE_RE = re.compile(r"\b(?:tele|televisor|tv|televisi[oó]n)\b", re.IGNORECASE)
_VOCATIVO = re.compile(r"^\W*(?:(?:oye|hey|ori[oó]n|oriel|bmo|bimo|vimo|por\s+favor|porfa)\b\W*)+", re.I)
_DICTADO = re.compile(r"^(?:recuerda(?:me|nos)?|acuerdate de que|anota(?:me)?|apunta(?:me)?"
                       r"|no me dejes olvidar|encargate de|(?:crea|pon|agrega)(?:me)? un recordatorio"
                       r"|(?:abre|abrir) (?:youtube|spotify) y (?:pon(?:me)?|reproduce))\b")
_MENCION = re.compile(r"^(?:no(?! me dejes olvidar| me (?:hables|molestes|interrumpas|avises)\b| puedo entrar a (?:jelly|yeli)\s*fin\b)|nunca|tampoco"
                      r"|(?:si|cuando) (?:yo )?(?:te )?(?:digo|diga|dijera)"
                      r"|(?:que (?:pasa|significa|harias) si|que significa|como se dice|como se escribe)"
                      r"|(?:el (?:correo|mensaje|video)|la (?:pagina|tele|cancion)) dice|repite|traduce"
                      # R08: citas y relatos («dijiste apaga…», «dile que reinicie…», «cómo se apaga…», «ayer apagué…»)
                      r"|(?:(?:tu|usted|ella|el|alguien) )?(?:te |le |me |les |nos )?(?:dijiste|dijo|dije|dijeron|decias|escribiste|escribi|lei|escuche)"
                      r"|(?:dile|diles|dime que|cuentale|avisale) (?:a \w+ )?que"
                      r"|(?:como|donde|cuando|por que|para que) (?:se|puedo|debo|deberia|podria)"
                      r"|(?:ayer|anoche|antier|la semana pasada|el mes pasado) )\b")


def sin_vocativo(text):
    return _VOCATIVO.sub("", text).strip(_STRIP_CHARS)


def accion_final(nombre, args, texto):
    """Buscar en YouTube abre los resultados. Pedir reproducción usa el primer video."""
    if nombre == "open_youtube" and args.get("query") and re.match(
            r"^(?:pon(?:me)?|toca(?:me)?|reprod[uú]ce(?:me)?|play)\b", sin_vocativo(texto), re.I):
        return "reproducir_youtube", {"consulta": args["query"]}
    return nombre, args


def es_mencion(text):
    """Un ejemplo o una negación no autoriza acciones, tampoco por el router o el LLM."""
    plano = " ".join(_fold(sin_vocativo(text)).split())
    return bool(_MENCION.match(plano) or re.search(
        r"\b(?:no|nunca) (?:me )?(?:abr[ae]s?|enciendas?|prendas?|apagu?e?s?|borres?|borra|"
        r"elimines?|quita|quites|reinicies?|reinicia|pongas?|pon|ejecutes?|mandes?|envies?|llames?)\b", plano)
        and not _DICTADO.match(plano))

# Para partir una frase cuando cada pedazo lo elige el router (no solo atajos): «luego», «después»,
# «y luego», «;» parten siempre; «y» y «,» solo si lo que sigue empieza con una orden («baja el volumen
# y apágalo» sí; «busca perros y gatos» o «pon salsa y merengue» no).
_VERBOS_ORDEN = (r"pon|prende|enciende|apaga|abre|cierra|baja|sube|busca|dime|di|muestra|ensena|quita|borra"
                 r"|para|pausa|sigue|continua|cambia|silencia|recuerda|crea|agrega|anota|apunta|lee|mira|revisa"
                 r"|cuenta|reproduce|inicia|activa|desactiva|oculta|esconde|haz|toma|captura|manda|envia|llama"
                 r"|calcula|traduce|programa|avisa|despierta|suspende|reinicia|minimiza|maximiza|vuelve|ve|sal")
_ORDEN_AL_INICIO = re.compile(
    rf"^[¿¡]*(?:(?:tambien|ademas|porfa|por\s+favor)\s+)*(?:{_VERBOS_ORDEN}|cuanta bateria|que hora es)"
    r"(?:me|te|lo|la|los|las|le|les|nos|selo|sela)*\b")
_CONECTOR_FUERTE_RE = re.compile(r"\s*(?:,\s*)?(?:\by\s+(?:luego|despu[eé]s)\b|\bluego\b|\bdespu[eé]s\b|;)\s*",
                                 re.IGNORECASE)
_CONECTOR_DEBIL_RE = re.compile(r"\s*(?:,\s*(?:y\s+)?|\by\s+(?:tambi[eé]n\s+)?)", re.IGNORECASE)


def partir_ordenes(text):
    """Pedazos de una frase con varias órdenes (ver _VERBOS_ORDEN). Una sola orden → [text]."""
    if not text:
        return []
    text = sin_vocativo(text)
    if _DICTADO.match(_fold(text)) or es_mencion(text):
        return [text]
    if (_TELE_RE.search(text) and re.fullmatch(
            r"busca(?:me)? .+ y (?:pon|reproduce)(?:lo|la)(?: por favor)?", _fold(text))):
        from tools.multimedia import pedido_youtube_tv
        if pedido_youtube_tv(text):
            return [text]
    # El aviso final forma parte del encargo, incluso si lleva «luego».
    if re.fullmatch(r"(?:(?:podrias|puedes)\s+)?(?:revisa|averigua|mira|fijate)\b[^;]+"
                    r"\s+y\s+(?:luego|despues)\s+me\s+(?:avisas|cuentas|dices)", _fold(text)):
        return [text]
    pedazos = []
    for trozo in _CONECTOR_FUERTE_RE.split(text):
        trozo = trozo.strip(_STRIP_CHARS)
        if not trozo:
            continue
        actual, inicio = [], 0
        for m in _CONECTOR_DEBIL_RE.finditer(trozo):
            siguiente = _fold(trozo[m.end():]).strip()
            if m.start() > inicio and _ORDEN_AL_INICIO.match(siguiente):
                actual.append(trozo[inicio:m.start()])
                inicio = m.end()
        actual.append(trozo[inicio:])
        pedazos += [p.strip(_STRIP_CHARS) for p in actual if p.strip(_STRIP_CHARS)]
    return pedazos


def _en_tele(p, en_la_tele):
    if not en_la_tele or _TELE_RE.search(p) or re.search(
            r"\b(?:portatil|pc|computador[a]?|laptop|spotify|celular)\b", _fold(p)):
        return None
    if re.fullmatch(r"apaga(?:lo|la)(?: por favor)?", _fold(p)):
        return "apaga la tele"
    if re.match(r"^(?:abre|pon|reproduce)\b", _fold(p)):
        return f"{p} en la tele"
    return None


def match_varios_con(text, elegir, config=None):
    """Como match_varios, pero cada pedazo que no sea atajo lo elige `elegir(pedazo)` → (tool, args) o
    None (el router afinado). Solo si TODOS los pedazos tienen tool; si no, None (va la frase entera).
    Tras un pedazo de la tele, los siguientes prueban primero con «en la tele» («apágalo»)."""
    pedazos = partir_ordenes(text)
    if not 2 <= len(pedazos) <= 6:
        return None
    # Único dispositivo con control de volumen en el catálogo. Nunca inferir apagar la PC.
    if (len(pedazos) == 2 and re.fullmatch(r"(?:baja|sube) el volumen(?: a \w+)?", _fold(pedazos[0]))
            and re.fullmatch(r"apaga(?:lo|la)", _fold(pedazos[1]))):
        pedazos[0] = re.sub(r"(?i)\bvolumen\b", "volumen de la tele", pedazos[0])
    acciones, en_la_tele = [], False
    for p in pedazos:
        con_tele = _en_tele(p, en_la_tele)
        accion = con_tele and match_shortcut(con_tele, config)
        usado = con_tele if accion else p
        accion = accion or match_shortcut(p, config)
        if not accion:
            if con_tele:
                con_tele = f"{p} en la tele"
            accion = con_tele and elegir(con_tele)
            usado = con_tele if accion else p
            accion = accion or elegir(p)
        if not accion or not accion[0] or accion[0] in _FRASE_ENTERA:
            return None
        if accion[0].startswith("system_") and len(acciones) + 1 != len(pedazos):
            return None
        acciones.append((accion[0], accion[1] or {}, usado))
        en_la_tele = accion[0].startswith("tv_") or accion[0] == "youtube_tv"
    return acciones


def match_varios(text, config=None):
    """Varias órdenes en una frase. Devuelve [(tool, args), ...] solo si la frase se parte en 2 o más
    pedazos y CADA pedazo es un atajo; si no, None (y se usa match_shortcut con la frase entera).
    Así «busca perros y gatos» sigue siendo una sola búsqueda («gatos» solo no es un atajo)."""
    acciones = match_varios_con(text, lambda _: None, config)
    return [(nombre, args) for nombre, args, _ in acciones] if acciones else None


_ABRO_INICIAL = re.compile(r"^(\W*)([Aa]br(?:o|es))\b")


def _corregir_stt(text):
    """Nemotron transcribe «abre» como «Abro» o «Abres» al empezar la frase. Solo al principio y con la
    misma longitud («Abres» → «Abre »), para que las posiciones sigan sirviendo."""
    def cambiar(m):
        verbo = ("Abre" if m.group(2)[0] == "A" else "abre").ljust(len(m.group(2)))
        return m.group(1) + verbo
    return _ABRO_INICIAL.sub(cambiar, text, count=1)


_ENERGIA_TV = {
    "tv_encender": re.compile(r"(?:enciende|prende|encender|prender)(?:me|la|lo)?\b"),
    "tv_apagar": re.compile(r"(?:apaga|apagar)(?:me|la|lo)?\b"),
}


def _orden_energia_tv(nombre, inicio):
    # Mencionar la tele no basta para decidir entre encender y apagar.
    if nombre == "tv_apagar" and re.fullmatch(
            r"paga (?:el televisor|la (?:tele|tv|television))(?: por favor)?", inicio):
        return True  # Atajo histórico para «apaga» sin la a inicial.
    verbo = _ENERGIA_TV[nombre]
    pedido = re.sub(r"^(?:puedes|podrias|quiero que|intenta)\s+", "", inicio)
    return bool(verbo.match(pedido))


def match_shortcut(text, config=None):
    """Busca si `text` dispara el atajo de algún tool registrado.

    Devuelve (nombre_tool, args) o None. Respeta ``config_flag`` de cada tool.
    Si varios atajos coinciden, gana el MÁS ESPECÍFICO (el que tiene más texto
    literal y menos {huecos}); en empate, el primero registrado. Así
    "abre youtube en la tele" gana a "abre youtube" sin importar el orden de carga.
    """
    if not text or not text.strip() or es_mencion(text):
        return None
    config = config or {}
    text = re.sub(r"^\W*(?:oye\W+)?ori[oó]n\b[\s,.:!]*", "", text, flags=re.I)
    text = _corregir_stt(text)
    if re.fullmatch(r"abre\s+y\s+spotify\W*", text, re.I):
        text = "abre spotify"
    folded_text = _fold(text)
    inicio = _fold(sin_vocativo(text))
    if _TELE_RE.search(inicio) and re.search(r"you\s*tube", inicio):
        from tools.multimedia import pedido_youtube_tv
        pedido = pedido_youtube_tv(sin_vocativo(text))
        if pedido:
            return pedido
    if (inicio.removeprefix("y ").startswith(("calcula", "cuanto ", "cual es ", "raiz ", "la raiz "))
            or inicio[:1].isdigit() or " al cuadrado" in inicio or " al cubo" in inicio):
        from core.numeros_habla import expresion_hablada
        expresion = expresion_hablada(inicio)
        if expresion:
            return "calculate", {"expression": expresion}
    # Una instrucción dictada dentro de otra es contenido. Solo compiten los manejadores
    # compatibles con el verbo inicial, aunque una frase interna sea más específica.
    permitidos = None
    if re.match(r"^(?:recuerda(?:me|nos)?|anota(?:me)?|apunta(?:me)?|no me dejes olvidar"
                r"|(?:crea|pon|agrega)(?:me)? un recordatorio)\b", inicio):
        permitidos = {"crear_recordatorio", "listar_recordatorios", "recordar"}
    elif re.match(r"^(?:busca(?:me|r)?|investiga|averigua)\b", inicio):
        permitidos = {"search_web", "deep_research", "clima", "open_youtube", "spotify_musica"}
        if inicio.startswith("averigua "):
            permitidos.add("encargar")
    elif re.match(r"^encargate de\b", inicio):
        permitidos = {"encargar"}
    elif re.match(r"^abre (?:youtube|spotify) y (?:pon(?:me)?|reproduce)\b", inicio):
        permitidos = {"reproducir_youtube", "spotify_musica", "youtube_tv"}

    best = None  # (clave_de_especificidad, tool, args)
    intencion_recordatorio = None
    for idx, sc in enumerate(_SHORTCUTS):
        if permitidos is not None and sc["tool"] not in permitidos:
            continue
        if sc["tool"] == "crear_recordatorio":
            if intencion_recordatorio is None:
                from core.recordatorios import pide_recordatorio
                intencion_recordatorio = pide_recordatorio(text)
            if not intencion_recordatorio:
                continue
        if sc["flag"] and not config.get(sc["flag"], True):
            continue
        haystack = folded_text if sc["folded"] else text
        m = sc["regex"].search(haystack)
        if not m:
            continue
        if sc["tool"] in _ENERGIA_TV and not _orden_energia_tv(sc["tool"], inicio):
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
        if sc["regex"].groupindex and not args and m.lastindex:
            continue
        if not sc["regex"].groupindex and sc["text_arg"]:
            args[sc["text_arg"]] = text.strip()

        total = m.end() - m.start()
        key = (int(sc["tool"] == "consultar_calendario"), total - captured, total, -idx)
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


def validar_propuesta(nombre, args, texto, esquemas):
    """Contrastar la selección probabilística con la petición y el catálogo de este turno."""
    from llm.router_fg import corregir_args
    from core.numeros_habla import duracion_segundos, numero
    from core.permisos import SISTEMA, WEB
    nombre = nombre_canonico(nombre)
    schema = next((s["function"] for s in esquemas if s["function"]["name"] == nombre), None)
    if not schema or es_mencion(texto) or not tiene_evidencia(nombre, texto):
        return None
    if nombre == "crear_recordatorio":
        from core.recordatorios import pide_recordatorio
        if not pide_recordatorio(texto):
            return None
    # Los servicios y las cuentas personales solo se invocan desde sus patrones explícitos.
    if nombre in {"consultar_jellyfin", "consultar_errores_jellyfin", "consultar_arr", "reiniciar_jellyfin"}:
        return None
    plano = _fold(sin_vocativo(texto))
    # Una petición de ideas o consejos no basta para inferir una acción del modelo.
    if nombre in WEB | {"listar_recordatorios"} and re.match(
            r"^(?:dame (?:una idea|ideas)|que puedo hacer|(?:puedes |podrias )?"
                r"recomendarme|recomiendame|quiero saber\W+como (?:preparar|hacer))\b", plano):
        return None
    if nombre in SISTEMA:
        verbos = {"system_shutdown": r"apaga(?:r|me)?", "system_reboot": r"reinicia(?:r|me)?",
                  "system_suspend": r"suspende(?:r|me)?|dormir|reposo"}
        if not (re.search(r"\b(?:" + verbos[nombre] + r")\b", plano)
                and re.search(r"\b(?:computador[a]?|pc|equipo|portatil|laptop|compu|ordenador)\b", plano)
                and not _TELE_RE.search(texto)):
            return None
    if nombre in {"youtube_tv", "buscar_youtube_tv"}:
        # Los modelos no eligen el destino ni el identificador de video.
        from tools.multimedia import pedido_youtube_tv
        pedido = pedido_youtube_tv(sin_vocativo(texto))
        return pedido if pedido and pedido[0] == nombre else None
    if nombre in {"open_youtube", "reproducir_youtube"} and _TELE_RE.search(texto):
        return None
    if nombre.startswith("tv_") and not _TELE_RE.search(texto):
        return None
    if nombre in _ENERGIA_TV and not _orden_energia_tv(nombre, plano):
        return None
    if nombre == "set_timer" and not duracion_segundos(texto):
        return None
    if nombre == "tv_fijar_volumen" and numero(texto) is None:
        return None
    # Una sugerencia del modelo no puede ampliar el acceso a la cuenta ni emitir un mensaje.
    if nombre in {"consultar_correo", "consultar_calendario", "send_whatsapp", "olvidar",
                  "quitar_recordatorios", "completar_recordatorio"}:
        return None
    parametros = schema.get("parameters", {})
    corregidos = corregir_args(nombre, args, texto)
    limpios = {k: v for k, v in corregidos.items() if k in parametros.get("properties", {})}
    if not all(k in limpios for k in parametros.get("required", [])):
        return None
    if nombre in WEB | {"open_youtube", "reproducir_youtube", "spotify_musica", "youtube_tv",
                        "recordar", "encargar", "abrir_app", "crear_recordatorio"}:
        if any(not isinstance(v, str) or not _palabras(v) <= _palabras(texto) for v in limpios.values()):
            return None
    return nombre, limpios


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
