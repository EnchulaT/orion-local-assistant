"""Memoria de largo plazo: datos que el usuario pide recordar («mi hermana se llama Ana»).

Archivo JSON propio (`memoria_larga.json`, ignorado por git). Lógica pura y con la ruta como
parámetro, para probarla sin tocar datos reales. Los tools están en tools/mis_tools/memoria_larga.py.
"""
import json
from pathlib import Path

ARCHIVO = "memoria_larga.json"
MAX_EN_PROMPT = 10


def _leer(ruta):
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [d for d in datos if isinstance(d, str)]


def _guardar(ruta, datos):
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def recordar(dato, ruta=ARCHIVO):
    dato = dato.strip().rstrip(".")
    datos = _leer(ruta)
    if dato and dato not in datos:
        _guardar(ruta, datos + [dato])
    return datos + [dato] if dato and dato not in datos else datos


def listar(ruta=ARCHIVO):
    return _leer(ruta)


def olvidar(texto, ruta=ARCHIVO):
    """Borra los datos que contengan `texto` (sin distinguir mayúsculas). Devuelve cuántos."""
    datos = _leer(ruta)
    quedan = [d for d in datos if texto.strip().lower() not in d.lower()]
    if len(quedan) != len(datos):
        _guardar(ruta, quedan)
    return len(datos) - len(quedan)


def para_prompt(ruta=ARCHIVO):
    """Una línea compacta con los últimos datos, o '' si no hay."""
    datos = _leer(ruta)[-MAX_EN_PROMPT:]
    return ("Things the user asked you to remember: " + "; ".join(datos) + ".") if datos else ""
