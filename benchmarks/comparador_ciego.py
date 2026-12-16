#!/usr/bin/env python3
"""E07: comparar respuestas sin saber qué modelo las escribió.

Entrada: JSON {caso: {modelo: respuesta}}. La hoja (hoja.md + puntuaciones.json) usa letras; la clave
y la semilla quedan aparte, en benchmarks/privado/, y solo se cruzan cuando todo tiene nota (1 a 5).

Uso:
    ./venv/bin/python benchmarks/comparador_ciego.py preparar respuestas.json --semilla 7
    ./venv/bin/python benchmarks/comparador_ciego.py revelar
"""
import argparse
import hashlib
import json
import random
import string
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
HOJA = RAIZ / "benchmarks" / "results" / "ciega"
PRIVADO = RAIZ / "benchmarks" / "privado" / "ciega"


def mezclar(respuestas, semilla):
    """(hoja {caso: {letra: texto}}, clave {caso: {letra: modelo}}). La misma semilla y las mismas
    respuestas dan siempre la misma mezcla."""
    modelos = sorted({m for por_modelo in respuestas.values() for m in por_modelo})
    azar = random.Random(semilla)
    hoja, clave = {}, {}
    for caso in sorted(respuestas):
        if sorted(respuestas[caso]) != modelos:
            raise ValueError(f"{caso}: faltan respuestas de algún modelo; la comparación no sería justa")
        orden = list(modelos)
        azar.shuffle(orden)
        clave[caso] = dict(zip(string.ascii_uppercase, orden))
        hoja[caso] = {letra: respuestas[caso][m] for letra, m in clave[caso].items()}
    return hoja, clave


def _huella(hoja):
    return hashlib.sha256(json.dumps(hoja, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _json(ruta, datos):
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def preparar(respuestas, semilla, dir_hoja=HOJA, dir_privado=PRIVADO):
    dir_hoja, dir_privado = Path(dir_hoja), Path(dir_privado)
    if (dir_hoja / "puntuaciones.json").exists() or (dir_privado / "clave.json").exists():
        raise FileExistsError(f"Ya hay una evaluación en {dir_hoja}; muévela antes de preparar otra.")
    hoja, clave = mezclar(respuestas, semilla)
    dir_hoja.mkdir(parents=True, exist_ok=True)
    dir_privado.mkdir(parents=True, exist_ok=True)
    lineas = ["# Respuestas a ciegas", "",
              "Pon en `puntuaciones.json` una nota de 1 (mala) a 5 (muy buena) para cada letra.", ""]
    for caso, letras in hoja.items():
        lineas += [f"## {caso}", "", *[f"- **{letra}**: {texto}" for letra, texto in letras.items()], ""]
    (dir_hoja / "hoja.md").write_text("\n".join(lineas), encoding="utf-8")
    _json(dir_hoja / "puntuaciones.json", {c: dict.fromkeys(letras) for c, letras in hoja.items()})
    _json(dir_privado / "clave.json", {"semilla": semilla, "hoja": _huella(hoja), "clave": clave})
    _json(dir_hoja / "hoja.json", hoja)


def revelar(dir_hoja=HOJA, dir_privado=PRIVADO):
    """Media por modelo. Falla si falta alguna nota o la clave es de otra hoja."""
    dir_hoja = Path(dir_hoja)
    hoja = json.loads((dir_hoja / "hoja.json").read_text(encoding="utf-8"))
    guardado = json.loads((Path(dir_privado) / "clave.json").read_text(encoding="utf-8"))
    if guardado["hoja"] != _huella(hoja):
        raise ValueError("La clave no corresponde a esta hoja.")
    notas = json.loads((dir_hoja / "puntuaciones.json").read_text(encoding="utf-8"))
    faltan = [f"{c}/{letra}" for c, letras in hoja.items() for letra in letras
              if notas.get(c, {}).get(letra) not in (1, 2, 3, 4, 5)]
    if faltan:
        raise ValueError(f"{len(faltan)} respuestas sin nota válida (la primera: {faltan[0]}).")
    por_modelo = {}
    for caso, letras in guardado["clave"].items():
        for letra, modelo in letras.items():
            por_modelo.setdefault(modelo, []).append(notas[caso][letra])
    return {m: {"n": len(v), "media": sum(v) / len(v)} for m, v in sorted(por_modelo.items())}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ordenes = ap.add_subparsers(dest="orden", required=True)
    p = ordenes.add_parser("preparar")
    p.add_argument("respuestas", type=Path)
    p.add_argument("--semilla", type=int, required=True)
    ordenes.add_parser("revelar")
    args = ap.parse_args()
    if args.orden == "preparar":
        preparar(json.loads(args.respuestas.read_text(encoding="utf-8")), args.semilla)
        print(f"Hoja en {HOJA}; clave aparte en {PRIVADO}.")
    else:
        for modelo, r in revelar().items():
            print(f"{modelo}: {r['media']:.2f} (n={r['n']})")


if __name__ == "__main__":
    main()
