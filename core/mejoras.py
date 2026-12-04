"""¿Qué mejoraría BMO? Lo saca de sus propios logs (logs/bmo-*.log), sin LLM: es determinístico.

Señales, por turno:
  - no supo: dijo «No encontré información…», «No estoy seguro de cómo hacer eso», «No encontré
    ninguna aplicación…», o el turno terminó en «No entendí eso»;
  - lo repetiste: el turno siguiente se parece mucho (te cortó o no te entendió);
  - lento: más de LENTO_MS hasta la primera palabra;
  - error: un Traceback o «Se colgó el cerebro».

`propuestas(carpeta, dias)` devuelve las ideas ordenadas por cuántas veces pasó, cada una con una
frase para decir y un detalle en markdown (con ejemplos) para pasarle a Claude Code.
"""
import datetime as dt
import difflib
import glob
import json
import os
import re
from collections import namedtuple

from core.alucinaciones import es_alucinacion_de_respaldo, es_basura, normalizar

LENTO_MS = 8000
NO_SUPO = ("No encontré información", "No estoy seguro de cómo hacer eso", "No encontré ninguna aplicación",
           "No pude", "Busqué, pero no encontré")

Turno = namedtuple("Turno", "texto dicho no_entendido lat ruta")
Propuesta = namedtuple("Propuesta", "clave frase detalle veces")

_HEARD = re.compile(r"^Heard(?: \(\w+\))?: '(.*)'$")
_DICHO = re.compile(r"^\[PIPER SPEAKING\] '(.*)'$")


def turnos_de_log(lineas):
    """[Turno] de un log, en orden."""
    turnos, actual = [], None
    for linea in lineas:
        linea = linea.rstrip("\n")
        if m := _HEARD.match(linea):
            if actual:
                turnos.append(Turno(**actual))
            # Lo que whisper inventó con ruido no es algo que hayas pedido.
            if es_basura(m[1]) or es_alucinacion_de_respaldo(m[1]):
                actual = None
                continue
            actual = {"texto": m[1], "dicho": [], "no_entendido": False, "lat": {}, "ruta": None}
        elif actual is None:
            continue
        elif m := _DICHO.match(linea):
            actual["dicho"].append(m[1])
        elif "IDLE: No entendí eso" in linea:
            actual["no_entendido"] = True
        elif linea.startswith("[LAT]"):
            try:
                actual["lat"] = json.loads(linea[5:])
                actual["ruta"] = actual["lat"].get("ruta")
            except ValueError:
                pass
    if actual:
        turnos.append(Turno(**actual))
    return turnos


def _parecidas(a, b):
    a, b = normalizar(a), normalizar(b)
    if not a or not b:
        return False
    corta, larga = sorted((a, b), key=len)
    return larga.startswith(corta[: max(8, len(corta) // 2)]) or difflib.SequenceMatcher(None, a, b).ratio() > 0.6


def _grupos(textos):
    """[(ejemplo, veces)] juntando los pedidos parecidos; el más repetido primero y, en empate, el
    más reciente (los textos vienen en orden cronológico)."""
    grupos = []
    for t in reversed(textos):
        for g in grupos:
            if _parecidas(t, g[0]):
                g[1] += 1
                break
        else:
            grupos.append([t, 1])
    return [tuple(g) for g in sorted(grupos, key=lambda g: -g[1])]


def _ejemplos(textos, n=3):
    return [t for t, _ in _grupos(textos)[:n]]


def analizar(turnos):
    """{clave: [textos]} de cada señal."""
    senales = {"no_supo": [], "repetido": [], "lento": [], "error": []}
    for i, t in enumerate(turnos):
        dicho = " ".join(t.dicho)
        if t.no_entendido or any(dicho.startswith(p) or f" {p}" in dicho for p in NO_SUPO):
            senales["no_supo"].append(t.texto)
        if i + 1 < len(turnos) and _parecidas(t.texto, turnos[i + 1].texto):
            senales["repetido"].append(turnos[i + 1].texto)
        if (t.lat.get("tts_primer_audio") or 0) > LENTO_MS:
            senales["lento"].append(t.texto)
        if any("Se colgó el cerebro" in d for d in t.dicho):
            senales["error"].append(t.texto)
    return senales


def _frase(clave, textos):
    n = len(textos)
    ejemplo, veces = _grupos(textos)[0]
    primero = f"«{ejemplo}»" + (f", {veces} veces" if veces > 1 else "")
    if clave == "no_supo":
        return (f"{n} veces no supe qué hacer, por ejemplo con {primero}. Podríamos hacer un tool para eso.",
                "Pedidos que BMO no supo resolver")
    if clave == "repetido":
        return (f"{n} veces tuviste que repetirme algo, como {primero}. Quizá te corté o no te entendí bien.",
                "Pedidos que el usuario tuvo que repetir (cortes o malas transcripciones)")
    if clave == "lento":
        return (f"{n} respuestas me tomaron más de {LENTO_MS // 1000} segundos, como {primero}. "
                "Podría responder más rápido.", f"Turnos con más de {LENTO_MS // 1000} s hasta la primera palabra")
    return (f"{n} veces se me colgó el cerebro, por ejemplo con {primero}.", "Turnos que terminaron en error")


def propuestas(carpeta="logs", dias=3, hoy=None):
    """[Propuesta] de los logs de los últimos `dias`, la más frecuente primero."""
    hoy = hoy or dt.date.today()
    turnos = []
    for ruta in sorted(glob.glob(os.path.join(carpeta, "bmo-*.log"))):
        m = re.search(r"bmo-(\d{8})-", os.path.basename(ruta))
        if m and (hoy - dt.datetime.strptime(m[1], "%Y%m%d").date()).days > dias:
            continue
        with open(ruta, encoding="utf-8", errors="replace") as f:
            turnos += turnos_de_log(f)
    salida = []
    for clave, textos in analizar(turnos).items():
        if not textos:
            continue
        frase, titulo = _frase(clave, textos)
        detalle = f"## {titulo} ({len(textos)})\n\n" + "\n".join(f"- «{t}»" for t in _ejemplos(textos, 10))
        salida.append(Propuesta(clave, frase, detalle, len(textos)))
    return sorted(salida, key=lambda p: -p.veces)
