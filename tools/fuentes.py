"""Fuentes de búsqueda gratis y sin clave, mejores que los fragmentos de DuckDuckGo para su caso:

  - clima: Open-Meteo (geocoding + pronóstico), datos de verdad y en una frase;
  - noticias: Google News RSS en español (es-419), con fecha, para «qué pasó con…», «último…»;
  - enciclopedia: resumen de Wikipedia en español, para «quién es…».

Ninguna manda nada tuyo: solo la consulta. User-Agent genérico (Wikipedia exige uno).
"""
import datetime as dt
import email.utils
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET

import requests

AGENTE = {"User-Agent": "BMO-asistente-de-voz/1.0 (proyecto personal)"}

# Códigos WMO de Open-Meteo -> cómo se dice.
_TIEMPO = {0: "despejado", 1: "casi despejado", 2: "parcialmente nublado", 3: "nublado", 45: "con niebla",
           48: "con niebla", 51: "con llovizna", 53: "con llovizna", 55: "con llovizna fuerte",
           61: "con lluvia suave", 63: "lloviendo", 65: "con lluvia fuerte", 66: "con lluvia helada",
           67: "con lluvia helada", 71: "nevando", 73: "nevando", 75: "con nevada fuerte",
           80: "con chubascos", 81: "con chubascos", 82: "con aguaceros fuertes", 95: "con tormenta",
           96: "con tormenta y granizo", 99: "con tormenta y granizo"}


def _get(url, timeout=5, **kw):
    from core import red
    red.exigir()
    r = requests.get(url, headers=AGENTE, timeout=timeout, **kw)
    r.raise_for_status()
    return r


# --- Clima ------------------------------------------------------------------------------------
def ubicar(lugar):
    """(nombre, lat, lon) de una ciudad, o None."""
    r = _get("https://geocoding-api.open-meteo.com/v1/search",
             params={"name": lugar, "count": 1, "language": "es"}).json()
    res = (r.get("results") or [None])[0]
    return (res["name"], res["latitude"], res["longitude"]) if res else None


def clima(lugar, manana=False):
    """El clima de `lugar` dicho en una o dos frases, o None si no se encontró el lugar."""
    sitio = ubicar(lugar)
    if not sitio:
        return None
    nombre, lat, lon = sitio
    d = _get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon, "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        "timezone": "auto", "forecast_days": 2}).json()
    i = 1 if manana else 0
    maxima, minima = round(d["daily"]["temperature_2m_max"][i]), round(d["daily"]["temperature_2m_min"][i])
    lluvia = d["daily"]["precipitation_probability_max"][i]
    lluvia_txt = f", con {lluvia} % de probabilidad de lluvia" if lluvia is not None else ""
    if manana:
        cielo = _TIEMPO.get(d["daily"]["weather_code"][1], "")
        return f"Mañana en {nombre}: {cielo}, máxima de {maxima} y mínima de {minima} grados{lluvia_txt}."
    ahora = round(d["current"]["temperature_2m"])
    cielo = _TIEMPO.get(d["current"]["weather_code"], "")
    return (f"En {nombre} ahora hay {ahora} grados{' y está ' + cielo if cielo else ''}. "
            f"Hoy, máxima de {maxima} y mínima de {minima}{lluvia_txt}.")


# --- Noticias -----------------------------------------------------------------------------------
def noticias(consulta, n=5, timeout=5):
    """[(titular, fuente, fecha)] de Google News en español, lo más reciente primero."""
    r = _get("https://news.google.com/rss/search", timeout=timeout,
             params={"q": consulta, "hl": "es-419", "gl": "CO", "ceid": "CO:es-419"})
    items = []
    for item in ET.fromstring(r.content).iter("item"):
        titulo = html.unescape(item.findtext("title") or "")
        fuente = item.findtext("source") or ""
        if fuente and titulo.endswith(f" - {fuente}"):
            titulo = titulo[: -len(fuente) - 3]
        try:
            fecha = email.utils.parsedate_to_datetime(item.findtext("pubDate") or "").date()
        except (TypeError, ValueError):
            fecha = None
        items.append((titulo.strip(), fuente, fecha))
    items.sort(key=lambda x: x[2] or dt.date.min, reverse=True)
    return items[:n]


# --- Wikipedia ----------------------------------------------------------------------------------
def wikipedia(termino, timeout=5):
    """(título, resumen) del artículo de Wikipedia en español que mejor coincide, o None."""
    r = _get("https://es.wikipedia.org/w/api.php", timeout=timeout, params={
        "action": "query", "list": "search", "srsearch": termino, "srlimit": 1, "format": "json"}).json()
    hits = r.get("query", {}).get("search", [])
    if not hits:
        return None
    titulo = hits[0]["title"]
    s = _get("https://es.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(titulo.replace(" ", "_")),
             timeout=timeout).json()
    resumen = re.sub(r"\s+", " ", s.get("extract") or "").strip()
    return (titulo, resumen) if resumen else None
