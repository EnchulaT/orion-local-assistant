"""Herramientas de búsqueda web, deep research y navegación en YouTube."""
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
import datetime as dt
import re
import unicodedata
import urllib.parse
import webbrowser
from tools import fuentes, paginas
from tools.registry import register_tool

try:
    from ddgs import DDGS
except ImportError:
    DDGS = None

try:
    import requests
except ImportError:
    requests = None

try:
    import trafilatura
except ImportError:
    trafilatura = None


def _get_search_region(context=None):
    """Elige región de DuckDuckGo acorde al idioma configurado (evita forzar 'us-en' en español)."""
    cfg = getattr(context, "config", None) or {}
    if cfg.get("search_region"):
        return cfg["search_region"]
    lang = (cfg.get("stt_language") or "es").lower()
    if lang.startswith("en"):
        return "us-en"
    # «wt-wt» (sin región) hacía que ddgs pidiera Wikipedia a «wt.wikipedia.org», que no existe (12-dic).
    return "es-es"


def _clean_text(text):
    return re.sub(r"\s+", " ", text or "").strip()


# --- 1. SEARCH_WEB ---

SEARCH_WEB_SCHEMA = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": (
            "Search the web for information you don't clearly know, "
            "including any person, place, product, game, or term you "
            "don't recognize with certainty, and any current "
            "events/news/prices/scores question. Use this instead of "
            "guessing whenever you are not 100% sure."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query, in a few plain keywords.",
                }
            },
            "required": ["query"],
        },
    },
}

# Atajo de búsqueda: preguntas que claramente piden información actual o desconocida. Así no hay
# que esperar ~3,5 s a que el LLM escriba la llamada (docs/superpowers/specs/2026-12-03-busqueda-
# rapida-design.md). Se prueban contra el texto original, sin distinguir mayúsculas. «Qué es X» NO
# está: las definiciones las responde bien el LLM sin buscar. Los atajos más largos ganan
# (registry.match_shortcut), así que «busca X en youtube» sigue siendo de open_youtube.
SEARCH_SHORTCUT_PATTERNS = [
    r"\bnoticias?\b",
    r"\bqui[eé]n\s+gan[oó]\b",
    # Lo que sigue va en un lookahead: no cuenta como texto literal, así «investiga quién es…»
    # sigue siendo de deep_research.
    r"\bqui[eé]n\s+es\b(?=\s+(?!tu\b|t[uú]\b)\w)",
    r"\bqui[eé]nes\s+son\b(?=\s+(?!tus\b)\w)",
    r"\bc[oó]mo\s+qued[oó]\b",
    r"\bresultados?\s+del?\b",
    r"\bcu[aá]ndo\s+(?:es|sale|juega|empieza|estrenan|se\s+estrena)\b",
    r"\bqu[eé]\s+pas[oó]\s+(?:con|en|ayer|hoy)\b",
    r"\bcu[aá]nto\s+(?:cuesta|vale|est[aá]\s+el\s+d[oó]lar)\b",
    r"\b[uú]ltim[oa]s?\s+(?:noticias|pel[ií]cula|disco|[aá]lbum|partido|cap[ií]tulo|temporada|versi[oó]n|canci[oó]n)\b",
    r"\bbusca(?:r|me|rme|n)?\b",      # «buscan»: así lo oye a veces el STT
]

# Muletillas que no sirven de consulta («¿Podrías buscar el clima en Cali, por fa?» -> «el clima en Cali»).
_MULETILLAS_RE = re.compile(
    r"^\s*(?:(?:hey|oye|oiga|bmo|vimo|bimo|ori[oó]n|oriel|uriel|orien|oriol)\b[\s,]*)*"
    r"(?:(?:me\s+)?(?:podr[ií]as|puedes|podr[ií]a|quiero\s+que|necesito\s+que)\s+)?"
    r"(?:busca(?:r|me|rme|n)?|averigua(?:r|me)?|dime|decirme)?\s*"
    r"(?:(?:en\s+)?internet\s+)?"
    r"(?:(?:informaci[oó]n\s+)?(?:sobre|acerca\s+de)\s+)?",
    re.IGNORECASE,
)
_CORTESIA_RE = re.compile(r"[\s,]*(?:por\s+fa(?:vor)?|porfa|gracias|(?:en|por)\s+internet)\b", re.IGNORECASE)


def limpiar_consulta(texto):
    """Quita muletillas y signos para que lo dicho sirva de consulta. Si no queda nada, devuelve el
    texto tal cual."""
    limpio = _CORTESIA_RE.sub("", texto or "")
    limpio = _MULETILLAS_RE.sub("", limpio.strip(" ¿?¡!.,"))
    limpio = limpio.strip(" ¿?¡!.,")
    return limpio or (texto or "").strip()


def _palabras(texto):
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                         if unicodedata.category(c) != "Mn")
    return {w for w in re.findall(r"\w+", sin_tildes) if len(w) > 3}


def recortar_nota(cuerpo, consulta, maximo=250):
    """Las frases de `cuerpo` que comparten más palabras con la consulta, en su orden original y hasta
    `maximo` caracteres. Menos texto que leer = el resumen empieza antes (~200 tokens/s en la iGPU)."""
    cuerpo = _clean_text(cuerpo)
    if len(cuerpo) <= maximo:
        return cuerpo
    frases = [f.strip() for f in re.split(r"(?<=[.!?;])\s+", cuerpo) if f.strip()]
    clave = _palabras(consulta)
    orden = sorted(range(len(frases)), key=lambda i: (-len(_palabras(frases[i]) & clave), i))
    elegidas, largo = set(), 0
    for i in orden:
        if largo + len(frases[i]) > maximo and elegidas:
            continue
        elegidas.add(i)
        largo += len(frases[i]) + 1
    texto = " ".join(frases[i] for i in sorted(elegidas))
    return texto[:maximo].rstrip()


def _buscar(tipo, consulta, region):
    from core import red
    red.exigir()                                   # modo sin internet: ni un socket
    with DDGS() as ddgs:
        return list(getattr(ddgs, tipo)(consulta, region=region, max_results=4))


_NOTICIOSA = re.compile(r"\b(?:noticias?|[uú]ltim[oa]s?|qu[eé]\s+pas[oó]|gan[oó]|qued[oó]|resultados?|hoy|cu[aá]ndo\s+(?:sale|es|estrena|juega|empieza)"
                       r"|actual(?:es|idad)?|news|latest|today)\b", re.IGNORECASE)
_QUIEN = re.compile(r"\b(?:qui[eé]n(?:es)?\s+(?:es|son|fue|era)|qu[eé]\s+es|qu[eé]\s+son)\b", re.IGNORECASE)


def _resultados(consulta, region, timeout):
    """Notas para el resumen, de varias fuentes a la vez y con tiempo máximo:
      - DuckDuckGo texto, siempre (y noticias de DDG si la consulta suena a noticia);
      - Google News (con fecha) si suena a noticia: «último…», «qué pasó…», «quién ganó…»;
      - Wikipedia si es «quién es / qué es…».
    Devuelve [(etiqueta, titulo, cuerpo, url)]: primero las fuentes más confiables para el caso."""
    noticiosa, quien = bool(_NOTICIOSA.search(consulta)), bool(_QUIEN.search(consulta))
    tareas = {"ddg": (lambda: _buscar("text", consulta, region))}
    if noticiosa:
        tareas["gnews"] = lambda: fuentes.noticias(consulta, timeout=timeout)
        tareas["ddg_news"] = lambda: _buscar("news", consulta, region)
    if quien:
        tareas["wiki"] = lambda: fuentes.wikipedia(_QUIEN.sub("", consulta).strip(" ¿?"), timeout=timeout)
    pool = ThreadPoolExecutor(max_workers=len(tareas))
    futuros = {k: pool.submit(f) for k, f in tareas.items()}
    wait(futuros.values(), timeout=timeout)
    pool.shutdown(wait=False, cancel_futures=True)
    salida = {}
    for k, f in futuros.items():
        if not f.done():
            print(f"[BUSQUEDA] '{k}' no respondió en {timeout} s.", flush=True)
            continue
        try:
            salida[k] = f.result()
        except Exception as e:
            print(f"[BUSQUEDA] Error en '{k}': {e}", flush=True)
    notas = []
    if salida.get("wiki"):
        titulo, resumen = salida["wiki"]
        notas.append(("Wikipedia", titulo, resumen, None))
    for titular, fuente, fecha in salida.get("gnews") or []:
        notas.append((f"Noticia {fecha.isoformat() if fecha else ''}".strip(), fuente, titular, None))
    for r in (salida.get("ddg_news") or [])[:2]:
        fecha = (r.get("date") or "")[:10]
        notas.append((f"Noticia {fecha}".strip(), r.get("title", ""), r.get("body", ""), r.get("url")))
    for r in salida.get("ddg") or []:
        notas.append(("Web", r.get("title", ""), r.get("body", r.get("snippet", "")), r.get("href")))
    print(f"[BUSQUEDA] Fuentes: {', '.join(f'{k}={len(v) if isinstance(v, list) else 1}' for k, v in salida.items() if v)}",
          flush=True)
    return notas


MAX_NOTAS = 7


def handle_search_web(args=None, context=None):
    args = args or {}
    value = args.get("query") or args.get("value")
    if not value:
        return "SEARCH_EMPTY"
    from core import local_primero                     # F06: métricas del equipo, sin salir a internet
    local = local_primero.responder(value, context)
    if local:
        return "SAY::" + local
    if DDGS is None:
        print("[BUSQUEDA] ddgs no está instalado.", flush=True)
        return "SEARCH_ERROR"

    consulta = limpiar_consulta(value)
    cfg = getattr(context, "config", None) or {}
    print(f"Searching web for: {consulta}...", flush=True)
    try:
        notas = _resultados(consulta, _get_search_region(context), float(cfg.get("search_timeout_s", 6)))
    except Exception as e:
        print(f"[BUSQUEDA] Error de conexión o de la librería: {e}", flush=True)
        return "SEARCH_ERROR"
    if not notas:
        print("[BUSQUEDA] Sin resultados.", flush=True)
        return "SEARCH_EMPTY"

    # El texto de las primeras páginas (tools/paginas.py): con solo titular y una línea el resumen no
    # puede contar casi nada. Lo que no llegue en busqueda_paginas_timeout_s se queda con su línea.
    n_paginas = int(cfg.get("busqueda_paginas", 0) or 0)
    urls = [n[3] for n in notas[:MAX_NOTAS] if n[3]][:n_paginas]
    texto_de = paginas.textos(urls, float(cfg.get("busqueda_paginas_timeout_s", 1.5))) if urls else {}
    largo_pagina = int(cfg.get("busqueda_paginas_chars", 1500))

    blocks = []
    for etiqueta, titulo, cuerpo, url in notas[:MAX_NOTAS]:
        if url in texto_de:
            cuerpo, maximo = texto_de[url], largo_pagina
        else:
            maximo = 450 if etiqueta == "Wikipedia" else 250
        blocks.append(f"[{etiqueta}] {_clean_text(titulo)}: {recortar_nota(cuerpo, consulta, maximo)}")
    hoy = dt.date.today().isoformat()
    return f"SEARCH RESULTS for '{consulta}' (today is {hoy}; prefer the most recent dates):\n" + "\n".join(blocks)


_NO_ENCONTRE = re.compile(r"^\W*(?:lo\s+siento[,.]?\s*)?(?:no\s+(?:encontr[eé]|hall[eé]|tengo|hay)\b)", re.IGNORECASE)
_BLOQUE = re.compile(r"^\[(?P<etiqueta>[^\]]+)\]\s*(?P<titulo>[^:]*):\s*(?P<cuerpo>.*)$")


def dijo_no_encontre(texto):
    """¿El resumen empieza con «No encontré…» / «Lo siento, no hay…»?"""
    return bool(_NO_ENCONTRE.match(texto or ""))


def titulares(resultado, n=2):
    """Los `n` primeros titulares de un SEARCH RESULTS (para cuando el modelo dice «no encontré» con
    resultados delante). En las de Google News el titular es el cuerpo; en las demás, el título."""
    salida = []
    for linea in (resultado or "").splitlines()[1:]:
        m = _BLOQUE.match(linea.strip())
        if not m:
            continue
        noticia_gnews = m["etiqueta"].startswith("Noticia") and len(m["cuerpo"]) < 200
        titular = (m["cuerpo"] if noticia_gnews else m["titulo"]).strip(" .")
        if titular and titular not in salida:
            salida.append(titular)
        if len(salida) >= n:
            break
    return salida


# --- Clima: datos de verdad (Open-Meteo), dichos directo sin pasar por el LLM ---
_LUGAR = re.compile(r"\b(?:en|de)\s+(?P<l>[^\W\d][\w]*(?:\s+(?!hoy\b|ma[nñ]ana\b|ahora\b|esta\b|este\b)[^\W\d][\w]*){0,2})",
                    re.IGNORECASE)
_NO_LUGAR = {"hoy", "mañana", "manana", "ahora", "la", "el", "esta", "este", "semana", "tarde", "noche", "casa"}


def lugar_del_texto(texto):
    """«¿cómo está el clima en Santa Marta mañana?» -> «Santa Marta» (o None)."""
    for m in _LUGAR.finditer(texto):
        palabras = [w for w in m["l"].split() if w.lower() not in _NO_LUGAR]
        if palabras and palabras[0].lower() not in ("el", "la"):
            return " ".join(palabras)
    return None


def handle_clima(args=None, context=None):
    texto = (args or {}).get("texto") or (args or {}).get("lugar") or ""
    cfg = getattr(context, "config", None) or {}
    lugar = lugar_del_texto(texto) or (args or {}).get("lugar") or cfg.get("ciudad")
    if not lugar:
        return "SAY::¿De qué ciudad? Dímela, o pon tu ciudad en config.local.json (clave ciudad)."
    manana = bool(re.search(r"\bma[nñ]ana\b", texto, re.IGNORECASE)) and "de la mañana" not in texto.lower()
    try:
        frase = fuentes.clima(lugar, manana=manana)
    except Exception as e:
        print(f"[CLIMA] Error: {e}", flush=True)
        return "SAY::No pude consultar el clima en este momento."
    return f"SAY::{frase}" if frase else f"SAY::No encontré el lugar {lugar}."


register_tool(
    "clima",
    {"type": "function", "function": {
        "name": "clima",
        "description": "Current weather and today's or tomorrow's forecast for a city (real data).",
        "parameters": {"type": "object", "properties": {
            "texto": {"type": "string", "description": "What the user said, word for word."},
            "lugar": {"type": "string", "description": "City, if the user named one."}},
            "required": []}}},
    handle_clima,
    aliases=["weather", "tiempo", "get_weather", "pronostico", "clima_actual"],
    patterns=[
        r"\b(?:el\s+)?clima\b.*",
        r"\bva\s+a\s+llover\b.*",
        r"\b(?:est[aá]|va\s+a\s+estar)\s+(?:lloviendo|haciendo\s+(?:fr[ií]o|calor))\b.*",
        r"\btemperatura\s+(?:en|de|hace|afuera)\b.*",
        r"\bpron[oó]stico\b.*",
        r"\bqu[eé]\s+tiempo\s+(?:hace|va\s+a\s+hacer)\b.*",
    ],
    text_arg="texto",
)


register_tool(
    "search_web",
    SEARCH_WEB_SCHEMA,
    handle_search_web,
    aliases=[
        "google", "browser", "news", "search_news", "lookup", "look_up",
        "find", "find_info", "internet", "web_search", "search",
        "check_news", "whats_new", "browse", "search_online", "search_the_web",
        "duckduckgo", "ddg"
    ],
    patterns=SEARCH_SHORTCUT_PATTERNS,
    text_arg="query",
    config_flag="busqueda_atajo",
)


# --- 2. DEEP_RESEARCH ---

DEEP_RESEARCH_SCHEMA = {
    "type": "function",
    "function": {
        "name": "deep_research",
        "description": (
            "Perform a DEEPER, multi-source investigation instead of a "
            "quick lookup -- more sources, full page content when "
            "possible, and a longer synthesized answer. Use this "
            "instead of search_web when the user asks for opinions "
            "about someone/something, a detailed analysis, or "
            "explicitly asks to research/investigate a topic in depth "
            "(e.g. 'investiga...', 'busca en profundidad...', "
            "'opiniones sobre...', 'qué se dice de...'). For a quick "
            "fact or a simple question, use search_web instead."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The topic or question to research in depth.",
                }
            },
            "required": ["query"],
        },
    },
}

DEEP_RESEARCH_TRIGGER_PATTERNS = [
    r"busca(?:r)?\s+en\s+profundidad",
    r"investiga(?:r|me)?\b",
    r"investigaci[oó]n\s+(?:sobre|de|acerca)",
    r"profundiza(?:r)?\b",
    r"opinion(?:es)?\s+sobre",
    r"qu[eé]\s+se\s+dice\s+de",
    r"qu[eé]\s+opinan?\s+(?:de|sobre)",
    r"an[aá]lisis\s+(?:detallado\s+|profundo\s+)?(?:de|sobre)",
    r"deep\s+research",
    r"investigate\b",
    r"research\s+(?:in\s+depth|deeply)",
]
_DEEP_RESEARCH_RE = re.compile("|".join(DEEP_RESEARCH_TRIGGER_PATTERNS), re.IGNORECASE)

def extract_deep_research_query(text):
    if not text or not _DEEP_RESEARCH_RE.search(text):
        return None
    return text.strip()

def handle_deep_research(args=None, context=None):
    args = args or {}
    query = args.get("query") or args.get("value")
    if not query:
        return "SEARCH_EMPTY"

    from core import red
    if not red.hay_internet():
        return "SAY::" + red.MENSAJE
    if DDGS is None:
        return "SEARCH_ERROR"

    max_results = 8
    max_sources = 4
    fetch_timeout = 5
    if context and hasattr(context, "config"):
        cfg = context.config
        max_results = cfg.get("deep_research_search_results", max_results)
        max_sources = cfg.get("deep_research_max_sources", max_sources)
        fetch_timeout = cfg.get("deep_research_fetch_timeout", fetch_timeout)

    print(f"Deep researching: {query}...", flush=True)
    region = _get_search_region(context)
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, region=region, max_results=max_results))
    except Exception as e:
        print(f"[DEBUG] Deep Research Search Error: {e}", flush=True)
        return "SEARCH_ERROR"

    if not results:
        return "SEARCH_EMPTY"

    seen_domains = set()
    deduped = []
    for r in results:
        url = r.get("href") or r.get("url") or ""
        domain = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        if domain and domain in seen_domains:
            continue
        seen_domains.add(domain)
        deduped.append(r)

    def _fetch_one(url):
        try:
            red.exigir()
            resp = requests.get(
                url,
                timeout=fetch_timeout,
                headers={"User-Agent": "Mozilla/5.0 (compatible; be-more-agent/1.0)"},
            )
            resp.raise_for_status()
            extracted = trafilatura.extract(resp.text)
            if extracted:
                return _clean_text(extracted)[:1500]
        except Exception as e:
            print(f"[DEBUG] Deep research fetch failed for {url}: {e}", flush=True)
        return None

    fetched_texts = {}
    if max_sources > 0 and requests is not None and trafilatura is not None:
        # Descargamos en paralelo un pequeño lote candidato para llenar hasta max_sources
        candidates = [
            (idx, r.get("href") or r.get("url") or "")
            for idx, r in enumerate(deduped[:max(max_sources * 2, max_sources)])
            if (r.get("href") or r.get("url"))
        ]
        if candidates:
            with ThreadPoolExecutor(max_workers=min(4, len(candidates))) as pool:
                future_map = {pool.submit(_fetch_one, url): idx for idx, url in candidates}
                for fut in as_completed(future_map):
                    idx = future_map[fut]
                    txt = fut.result()
                    if txt:
                        fetched_texts[idx] = txt

    blocks = []
    fetched_count = 0
    for idx, r in enumerate(deduped):
        i = idx + 1
        title = _clean_text(r.get('title', 'Sin título'))
        url = r.get('href') or r.get('url') or ""
        snippet = _clean_text(r.get('body', r.get('snippet', '')))
        full_text = None
        if fetched_count < max_sources and idx in fetched_texts:
            full_text = fetched_texts[idx]
            fetched_count += 1

        body = full_text if full_text else snippet[:450]
        source_kind = "texto completo" if full_text else "resumen"
        blocks.append(f"[Fuente {i} - {source_kind}] {title} ({url}): {body}")

    if not blocks:
        return "SEARCH_EMPTY"

    return f"DEEP RESEARCH RESULTS for '{query}':\n" + "\n\n".join(blocks)

register_tool(
    "deep_research",
    DEEP_RESEARCH_SCHEMA,
    handle_deep_research,
    aliases=["research", "investigate", "investigar", "profundizar", "deep_search", "in_depth_search", "opinions", "opiniones"],
    # Atajo: viaja con el tool; se apaga con "deep_research_enabled": false.
    patterns=DEEP_RESEARCH_TRIGGER_PATTERNS,
    text_arg="query",
    config_flag="deep_research_enabled",
)


# --- 3. OPEN_YOUTUBE ---

OPEN_YOUTUBE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "open_youtube",
        "description": (
            "Open YouTube in the browser, optionally with a search "
            "already typed in (e.g. to play a song or video the user "
            "asked for). Use this when the user asks to play, watch, "
            "or search something on YouTube."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What to search for on YouTube. Omit to just open the YouTube homepage.",
                }
            },
            "required": [],
        },
    },
}

YOUTUBE_QUERY_PATTERNS = [
    r"(?:pon|ponme|reproduce|reproduceme|toca|tocame)\s+(.+?)\s+en\s+youtube\b",
    r"busca(?:r|me)?\s+(.+?)\s+en\s+youtube\b",
    r"busca(?:r|me)?\s+en\s+youtube\s+(.+)",
    r"play\s+(.+?)\s+on\s+youtube\b",
]
_YOUTUBE_QUERY_RE = [re.compile(p, re.IGNORECASE) for p in YOUTUBE_QUERY_PATTERNS]
_YOUTUBE_OPEN_ONLY_RE = re.compile(r"\b(?:abre|abrir|open)\s+youtube\b", re.IGNORECASE)

def extract_youtube_query(text):
    if not text:
        return None, False
    for rx in _YOUTUBE_QUERY_RE:
        m = rx.search(text)
        if m:
            return m.group(1).strip(" .!?¿"), True
    if _YOUTUBE_OPEN_ONLY_RE.search(text):
        return None, True
    return None, False

def handle_open_youtube(args=None, context=None):
    args = args or {}
    query = (args.get("query") or args.get("value") or "").strip() or None
    if query:
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    else:
        url = "https://www.youtube.com"
    from core import red
    if not red.hay_internet():
        return "SAY::" + red.MENSAJE
    try:
        opened = webbrowser.open(url)
    except Exception as e:
        print(f"[YOUTUBE] Error abriendo navegador: {e}", flush=True)
        return "SAY::No pude abrir YouTube."
    if not opened:
        return "SAY::No pude abrir YouTube."
    if query:
        return f"SAY::Listo, busqué {query} en YouTube."
    return "SAY::Listo, abrí YouTube."

# Frases-atajo (equivalentes a YOUTUBE_QUERY_PATTERNS + _YOUTUBE_OPEN_ONLY_RE,
# que se conservan arriba solo para el modo legacy: "generic_tools_enabled": false).
_YT_VERBS = ("pon", "ponme", "reproduce", "reproduceme", "toca", "tocame")
_YT_SEARCH_VERBS = ("busca", "buscar", "buscame")
YOUTUBE_PHRASES = (
    [f"{v} {{query}} en youtube" for v in _YT_VERBS]
    + [f"{v} {{query}} en youtube" for v in _YT_SEARCH_VERBS]
    + [f"{v} en youtube {{query}}" for v in _YT_SEARCH_VERBS]
    + ["play {query} on youtube"]
    + ["abre youtube", "abrir youtube", "open youtube"]
)

register_tool(
    "open_youtube",
    OPEN_YOUTUBE_SCHEMA,
    handle_open_youtube,
    aliases=["youtube", "play_youtube", "watch_youtube", "youtube_search", "abrir_youtube"],
    phrases=YOUTUBE_PHRASES,
)
