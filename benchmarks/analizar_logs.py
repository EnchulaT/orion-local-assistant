#!/usr/bin/env python3
"""Resume los logs de BMO (`logs/*.log`) en markdown: turnos, rutas, tools, errores, latencias
`[LAT]` y transcripciones sospechosas. Solo lectura. Los logs son privados: no commitear la salida.

Uso:
    ./venv/bin/python benchmarks/analizar_logs.py logs/*.log > $TMPDIR/resumen.md
"""
import json
import re
import statistics
import sys
import unicodedata
from collections import Counter
from pathlib import Path

CAMPOS_LAT = ("fin_turno", "stt_listo", "llm_primer_token", "tts_primer_audio")
# Verbos con los que se dan comandos: una frase corta con uno de ellos no es sospechosa.
VERBOS_COMANDO = {
    "abre", "pon", "prende", "apaga", "sube", "baja", "busca", "reproduce", "dime", "investiga",
    "enciende", "abrir", "podrias", "podria", "cuentame", "dame", "explicame", "que", "cual", "cuanto", "cuanta", "como",
}
# Frases típicas de alucinación de whisper con audio casi vacío (sin tildes ni signos).
FRASES_ALUCINADAS = (
    "suscribete", "gracias por ver", "no olvides suscribirte", "all right", "thank you",
    "cuales son las que se han", "subtitulos realizados por",
)


def normalizar(texto):
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto.lower())
                         if not unicodedata.combining(c))
    return re.sub(r"[^\w\s]", " ", sin_tildes).split()


def es_sospechosa(texto):
    """True si la transcripción parece una alucinación de whisper."""
    palabras = normalizar(texto)
    if not palabras:
        return True
    plano = " ".join(palabras)
    if any(frase in plano for frase in FRASES_ALUCINADAS):
        return True
    if any(n >= 3 for n in Counter(palabras).values()):
        return True
    return len(palabras) <= 3 and not (set(palabras) & VERBOS_COMANDO)


def parsear_linea(linea):
    """Devuelve (tipo, dato) o None. Tipos: lat, heard, atajo, error."""
    linea = linea.strip()
    if linea.startswith("[LAT]"):
        try:
            return "lat", json.loads(linea[5:])
        except ValueError:
            return None
    m = re.match(r"Heard: '(.*)'$", linea)
    if m:
        return "heard", m.group(1)
    m = re.match(r"\[SHORTCUT\] (\w+)", linea)
    if m:
        return "atajo", m.group(1)
    if "Traceback" in linea or "[CRITICAL]" in linea or "LLM Error" in linea or "not found" in linea:
        return "error", linea[:120]
    return None


def resumir(lineas):
    res = {"turnos": 0, "rutas": Counter(), "atajos": Counter(), "errores": Counter(),
           "lat": {c: [] for c in CAMPOS_LAT}, "transcripciones": [], "sospechosas": []}
    for linea in lineas:
        parsed = parsear_linea(linea)
        if not parsed:
            continue
        tipo, dato = parsed
        if tipo == "lat":
            res["turnos"] += 1
            res["rutas"][dato.get("ruta", "?")] += 1
            for c in CAMPOS_LAT:
                if c in dato:
                    res["lat"][c].append(dato[c])
        elif tipo == "heard":
            res["transcripciones"].append(dato)
            if es_sospechosa(dato):
                res["sospechosas"].append(dato)
        elif tipo == "atajo":
            res["atajos"][dato] += 1
        else:
            res["errores"][dato] += 1
    return res


def percentil(valores, p):
    if not valores:
        return None
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, round(p * (len(ordenados) - 1)))]


def a_markdown(res):
    out = [f"- Turnos con `[LAT]`: {res['turnos']}; transcripciones: {len(res['transcripciones'])}",
           f"- Rutas: {dict(res['rutas'])}", f"- Atajos: {dict(res['atajos'])}", "",
           "| campo | p50 (ms) | p90 (ms) |", "|---|---|---|"]
    for c, vals in res["lat"].items():
        if vals:
            out.append(f"| {c} | {statistics.median(vals):.0f} | {percentil(vals, 0.9):.0f} |")
    out += ["", f"### Transcripciones sospechosas ({len(res['sospechosas'])})"]
    out += [f"- {t}" for t in res["sospechosas"]]
    out += ["", "### Errores"] + [f"- {n}× {e}" for e, n in res["errores"].most_common(10)]
    out += ["", "### Propuestas (nada se aplica solo)"]
    for frase, n in Counter(res["sospechosas"]).most_common(5):
        out.append(f"- Añadir a la lista de alucinaciones o revisar el audio: «{frase}» ({n}×)")
    for e, n in res["errores"].most_common(3):
        out.append(f"- Revisar el error repetido ({n}×): {e}")
    return "\n".join(out)


def main(rutas):
    for ruta in rutas:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            print(f"## {Path(ruta).name}\n\n{a_markdown(resumir(f))}\n")


if __name__ == "__main__":
    main(sys.argv[1:])
