#!/usr/bin/env python3
"""E28: elige la configuración de cada función con los filtros y pesos de E08.

Entrada: el JSON de candidatos de `informe_comparativo.py` y, opcionalmente, el JSON de E27
(`e27_competencia.json`) para repetir la elección «con Orión activo» (todas las funciones a la vez).
Salida: un perfil `{funcion: nombre}`. Si una función se queda sin candidatos válidos conserva
lo que tenía el perfil previo. `aplicar` escribe el perfil nuevo, lo verifica y, si falla,
devuelve el archivo al perfil previo.

Uso: ./venv/bin/python benchmarks/seleccion_configuracion.py candidatos.json \
        [--competencia benchmarks/results/e27_competencia.json] [--perfil perfil.json]
"""
import argparse
import json
import os
from pathlib import Path

from benchmarks.informe_comparativo import clasificar

# función del informe → función medida en E27
FUNCION_E27 = {"conversacion": "chat", "herramientas": "trabajador"}


def bajo_competencia(candidatos, e27):
    """Reescala latencia y estabilidad según lo medido con todo activo (E27).

    Latencia × (p50 junto / p50 solo). Estabilidad × fracción de peticiones que terminaron
    (completadas / (completadas + pérdidas)); una función sin dato de E27 no cambia.
    """
    salida = []
    for c in candidatos:
        clave = FUNCION_E27.get(c.get("funcion"))
        solo, junto = e27.get("sola", {}).get(clave), e27.get("junto", {}).get(clave)
        if not (solo and junto and solo["p50"] and c.get("latencia_ms") is not None):
            salida.append(dict(c))
            continue
        n_ok, perdidas = junto["n"], junto["perdidas"]
        terminan = n_ok / (n_ok + perdidas) if n_ok + perdidas else 1.0
        nuevo = dict(c, latencia_ms=c["latencia_ms"] * junto["p50"] / solo["p50"])
        if c.get("estabilidad") is not None:
            nuevo["estabilidad"] = c["estabilidad"] * terminan
        salida.append(nuevo)
    return salida


def seleccionar(candidatos, perfil_previo=None, e27=None):
    """Perfil nuevo `{funcion: nombre}` y el porqué de cada decisión."""
    perfil = dict(perfil_previo or {})
    if e27:
        candidatos = bajo_competencia(candidatos, e27)
    motivos = {}
    resultado = clasificar(candidatos)
    for funcion in {c["funcion"] for c in candidatos if c.get("funcion")}:
        datos = resultado.get(funcion, {"puestos": [], "descartados": []})
        if datos["puestos"]:
            ganador = datos["puestos"][0]["nombre"]
            motivos[funcion] = f"{ganador} ({datos['puestos'][0]['puntos']:.1f} puntos)"
            perfil[funcion] = ganador
        else:
            motivos[funcion] = ("sin candidato válido; se conserva " + str(perfil.get(funcion)) +
                                " (" + "; ".join(f"{d['nombre']}: {d['motivo']}" for d in datos["descartados"]) + ")")
    return perfil, motivos


def leer_perfil(ruta):
    ruta = Path(ruta)
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def _escribir(ruta, perfil):
    tmp = Path(str(ruta) + ".tmp")
    tmp.write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ruta)


def aplicar(perfil, ruta, verificar):
    """Escribe `perfil` en `ruta` y llama `verificar(perfil)`.

    Si devuelve algo falso o lanza, `ruta` vuelve a lo que tenía (o se borra si no existía).
    Devuelve True si el perfil nuevo quedó aplicado.
    """
    ruta = Path(ruta)
    existia = ruta.exists()
    previo = ruta.read_text(encoding="utf-8") if existia else None
    _escribir(ruta, perfil)
    try:
        ok = bool(verificar(perfil))
    except Exception:
        ok = False
    if not ok:
        if existia:
            ruta.write_text(previo, encoding="utf-8")
        else:
            ruta.unlink()
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidatos", type=Path)
    ap.add_argument("--competencia", type=Path, help="JSON de E27: repite la elección con todo activo")
    ap.add_argument("--perfil", type=Path, help="perfil previo; no se modifica, solo se lee")
    args = ap.parse_args()
    e27 = json.loads(args.competencia.read_text(encoding="utf-8")) if args.competencia else None
    perfil, motivos = seleccionar(json.loads(args.candidatos.read_text(encoding="utf-8")),
                                  leer_perfil(args.perfil) if args.perfil else None, e27)
    print(json.dumps({"perfil": perfil, "motivos": motivos}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
