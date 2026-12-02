"""Resume las líneas [LAT] de un log: p50, p90 y máximo por ruta y por etapa.

Uso:
    ./venv/bin/python benchmarks/latency_report.py /tmp/bmo.log
    cat /tmp/bmo.log | ./venv/bin/python benchmarks/latency_report.py
"""
import json
import math
import sys

PREFIJO = "[LAT] "


def parsear_lineas(lineas):
    """Devuelve los dicts de las líneas [LAT] válidas; ignora el resto."""
    registros = []
    for linea in lineas:
        pos = linea.find(PREFIJO)
        if pos < 0:
            continue
        try:
            dato = json.loads(linea[pos + len(PREFIJO):])
        except ValueError:
            continue
        if isinstance(dato, dict):
            registros.append(dato)
    return registros


def _percentil(ordenados, q):
    """Percentil por rango más cercano: ordenados[ceil(q*n) - 1]."""
    return ordenados[max(0, math.ceil(q * len(ordenados)) - 1)]


def resumir(registros):
    """{ruta: {etapa: {"n", "p50", "p90", "max"}}}."""
    por_ruta = {}
    for reg in registros:
        ruta = reg.get("ruta") or "sin_ruta"
        for etapa, valor in reg.items():
            if etapa == "ruta" or not isinstance(valor, (int, float)):
                continue
            por_ruta.setdefault(ruta, {}).setdefault(etapa, []).append(valor)

    resumen = {}
    for ruta, etapas in por_ruta.items():
        resumen[ruta] = {}
        for etapa, valores in etapas.items():
            ordenados = sorted(valores)
            resumen[ruta][etapa] = {
                "n": len(ordenados),
                "p50": _percentil(ordenados, 0.5),
                "p90": _percentil(ordenados, 0.9),
                "max": ordenados[-1],
            }
    return resumen


def formatear(resumen):
    """Tabla Markdown por ruta, en milisegundos desde fin_habla."""
    salida = []
    for ruta in sorted(resumen):
        salida.append(f"### Ruta: {ruta}\n")
        salida.append("| Etapa | n | p50 (ms) | p90 (ms) | máx (ms) |")
        salida.append("|---|---|---|---|---|")
        for etapa, s in sorted(resumen[ruta].items(), key=lambda kv: kv[1]["p50"]):
            salida.append(f"| {etapa} | {s['n']} | {s['p50']} | {s['p90']} | {s['max']} |")
        salida.append("")
    return "\n".join(salida)


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
            lineas = f.readlines()
    else:
        lineas = sys.stdin.readlines()
    registros = parsear_lineas(lineas)
    if not registros:
        print("No se encontraron líneas [LAT] en la entrada.")
        return 1
    print(formatear(resumir(registros)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
