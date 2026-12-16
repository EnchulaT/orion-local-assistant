#!/usr/bin/env python3
"""E08: clasificación por función con los pesos de la tabla de la fase E.

Entrada: JSON con una lista de candidatos:
  {"nombre", "funcion": "conversacion"|"herramientas", "calidad" y "exactitud" (0 a 1),
   "latencia_ms" (p50), "memoria_mib" (máximo), "estabilidad" (fracción de turnos sin fallo),
   "autorizado", "ejecucion_correcta"}
Primero se descarta; después se puntúa de 0 a 100. Latencia y memoria se puntúan como
mejor_valor / valor, así más puntos siempre es mejor.

Uso: ./venv/bin/python benchmarks/informe_comparativo.py candidatos.json > informe.md
"""
import argparse
import json
from pathlib import Path

PESOS = {"conversacion": {"calidad": 35, "exactitud": 10, "latencia_ms": 30, "memoria_mib": 15, "estabilidad": 10},
         "herramientas": {"calidad": 15, "exactitud": 45, "latencia_ms": 20, "memoria_mib": 10, "estabilidad": 10}}
MENOR_ES_MEJOR = ("latencia_ms", "memoria_mib")
MEMORIA_MAX_MIB = 8 * 1024        # §1: 8 GB de máximo (6 GB habitual)
ESTABILIDAD_MIN = 0.99


def motivo_descarte(c):
    faltan = [k for k in PESOS[c["funcion"]] if c.get(k) is None]
    if faltan:
        return f"falta {', '.join(faltan)}"
    motivos = []
    if c["memoria_mib"] > MEMORIA_MAX_MIB:
        motivos.append(f"memoria {c['memoria_mib']:.0f} MiB > {MEMORIA_MAX_MIB}")
    if c["estabilidad"] < ESTABILIDAD_MIN:
        motivos.append(f"estabilidad {c['estabilidad']:.0%}")
    if not c.get("autorizado"):
        motivos.append("sin autorización")
    if not c.get("ejecucion_correcta"):
        motivos.append("ejecución incorrecta")
    return "; ".join(motivos)


def clasificar(candidatos):
    """{funcion: {"puestos": [...], "descartados": [...]}}. Los empates comparten puesto."""
    salida = {}
    for funcion, pesos in PESOS.items():
        propios = [c for c in candidatos if c.get("funcion") == funcion]
        if not propios:
            continue
        validos = [c for c in propios if not motivo_descarte(c)]
        mejor = {k: min(c[k] for c in validos) for k in MENOR_ES_MEJOR} if validos else {}
        puestos = []
        for c in validos:
            puntos = sum(peso * (mejor[k] / c[k] if k in mejor else c[k]) for k, peso in pesos.items())
            puestos.append({**c, "puntos": round(puntos, 2)})
        puestos.sort(key=lambda f: (-f["puntos"], f["nombre"]))
        for i, f in enumerate(puestos):
            empata = i and f["puntos"] == puestos[i - 1]["puntos"]
            f["puesto"] = puestos[i - 1]["puesto"] if empata else i + 1
        salida[funcion] = {"puestos": puestos,
                           "descartados": [{**c, "motivo": motivo_descarte(c)} for c in propios if motivo_descarte(c)]}
    return salida


def a_markdown(resultado):
    lineas = ["# Informe comparativo", "",
              "Puntos de 0 a 100 (más es mejor). La elección final se confirma con el agente completo activo;",
              "si la mejora no es reproducible se conserva el modelo anterior.", ""]
    for funcion, datos in resultado.items():
        lineas += [f"## {funcion}", "", "| Puesto | Candidato | Puntos | Latencia p50 (ms) | Memoria máx (MiB) |",
                   "|---|---|---|---|---|"]
        lineas += [f"| {f['puesto']} | {f['nombre']} | {f['puntos']:.1f} | {f['latencia_ms']:.0f} | "
                   f"{f['memoria_mib']:.0f} |" for f in datos["puestos"]]
        if datos["descartados"]:
            lineas += ["", "Descartados:", ""]
            lineas += [f"- {f['nombre']}: {f['motivo']}" for f in datos["descartados"]]
        lineas.append("")
    return "\n".join(lineas)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidatos", type=Path)
    args = ap.parse_args()
    print(a_markdown(clasificar(json.loads(args.candidatos.read_text(encoding="utf-8")))))


if __name__ == "__main__":
    main()
