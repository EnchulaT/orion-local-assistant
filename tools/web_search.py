"""Herramientas de búsqueda web, deep research y navegación en YouTube."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import urllib.parse
import webbrowser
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
    return "wt-wt"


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

def handle_search_web(args=None, context=None):
    args = args or {}
    value = args.get("query") or args.get("value")
    if not value:
        return "SEARCH_EMPTY"

    if DDGS is None:
        print("[DEBUG] duckduckgo-search (DDGS) no está instalado.", flush=True)
        return "SEARCH_ERROR"

    print(f"Searching web for: {value}...", flush=True)
    region = _get_search_region(context)
    try:
        with DDGS() as ddgs:
            NEWS_HINTS = ("news", "noticias", "latest", "today", "hoy",
                          "actualidad", "trending", "happening")
            wants_news = any(h in value.lower() for h in NEWS_HINTS)
            results = []

            if wants_news:
                try:
                    results = list(ddgs.news(value, region=region, max_results=4))
                    if results:
                        print(f"[DEBUG] Found {len(results)} news result(s)", flush=True)
                except Exception as e:
                    print(f"[DEBUG] News Search Error: {e}", flush=True)

            if not results:
                try:
                    results = list(ddgs.text(value, region=region, max_results=4))
                    if results:
                        print(f"[DEBUG] Found {len(results)} text result(s)", flush=True)
                except Exception as e:
                    print(f"[DEBUG] Text Search Error: {e}", flush=True)

            if not results:
                print("[DEBUG] Search returned 0 results.", flush=True)
                return "SEARCH_EMPTY"

            blocks = []
            for i, r in enumerate(results[:4], start=1):
                title = _clean_text(r.get('title', 'No Title'))
                body = _clean_text(r.get('body', r.get('snippet', 'No Body')))
                blocks.append(f"[Source {i}] {title}: {body[:450]}")

            return f"SEARCH RESULTS for '{value}':\n" + "\n".join(blocks)
    except Exception as e:
        print(f"[DEBUG] Connection/Library Error: {e}", flush=True)
        return "SEARCH_ERROR"

register_tool(
    "search_web",
    SEARCH_WEB_SCHEMA,
    handle_search_web,
    aliases=[
        "google", "browser", "news", "search_news", "lookup", "look_up",
        "find", "find_info", "internet", "web_search", "search",
        "check_news", "whats_new", "browse", "search_online", "search_the_web",
        "duckduckgo", "ddg"
    ]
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
