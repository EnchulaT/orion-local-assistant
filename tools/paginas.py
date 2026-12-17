"""Texto de las páginas de una búsqueda, con trafilatura (local, gratis y sin clave).

Los resultados de DuckDuckGo traen titular y una línea: con eso el modelo no puede contar mucho. Aquí se
bajan en paralelo las primeras páginas, se saca el texto principal (sin menús ni anuncios) y se dejan
las frases que más tienen que ver con la consulta. Todo con un tope de tiempo: lo que no llegue a
tiempo se queda solo con su titular. Solo se pide la URL que dio el buscador; nada tuyo.
"""
import time
from concurrent.futures import ThreadPoolExecutor, wait

import requests

AGENTE = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/131.0 Safari/537.36", "Accept-Language": "es-419,es;q=0.9"}
_MAX_BYTES = 1_500_000      # páginas gigantes: no vale la pena


def extraer(url, timeout=1.5):
    """Texto principal de `url` (o "" si no se pudo: tiempo, PDF, página vacía...)."""
    import trafilatura
    from core import red
    try:
        red.exigir()
        r = requests.get(url, headers=AGENTE, timeout=timeout, stream=True)
        if r.status_code != 200 or "html" not in r.headers.get("Content-Type", ""):
            return ""
        html = r.raw.read(_MAX_BYTES, decode_content=True)
        r.close()
    except (requests.RequestException, OSError, ValueError):
        return ""
    try:
        return trafilatura.extract(html, include_comments=False, include_tables=False, favor_precision=True,
                                   deduplicate=True) or ""
    except Exception:
        return ""


def textos(urls, timeout_s=1.5, extraer_fn=extraer):
    """{url: texto} de las `urls` que respondieron dentro de `timeout_s` (en total, en paralelo)."""
    urls = [u for u in dict.fromkeys(urls) if u and u.startswith(("http://", "https://"))]
    if not urls:
        return {}
    t0 = time.monotonic()
    pool = ThreadPoolExecutor(max_workers=len(urls))
    futuros = {u: pool.submit(extraer_fn, u, timeout_s) for u in urls}
    wait(futuros.values(), timeout=timeout_s + 0.3)
    pool.shutdown(wait=False, cancel_futures=True)
    salida = {}
    for u, f in futuros.items():
        if f.done() and not f.exception() and f.result():
            salida[u] = f.result()
    print(f"[BUSQUEDA] Páginas: {len(salida)}/{len(urls)} en {time.monotonic() - t0:.1f} s", flush=True)
    return salida
