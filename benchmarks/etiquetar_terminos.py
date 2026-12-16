"""C05: vocabulario personal prioritario y sus ejemplos por categoría y partición.

No graba ni modifica el corpus. Cuenta cuántas grabaciones contienen cada término
(«ejemplos») y cuántas veces aparece («ocurrencias»). La comparación es insensible
a mayúsculas y tildes y exige límites de palabra, para que «RAM» no coincida con
«programa». El resultado se puede guardar en `benchmarks/corpus/terminos_personales.json`.

Uso:
    ./venv/bin/python -m benchmarks.etiquetar_terminos
    ./venv/bin/python -m benchmarks.etiquetar_terminos --escribir
"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from core.recordatorios import plegar

RAIZ = Path(__file__).resolve().parents[1]
DIR_CORPUS = RAIZ / "benchmarks" / "corpus"
TERMINOS_PRIORITARIOS = [
    ("Orión", "asistente"),
    ("Jellyfin", "servidor"),
    ("Omarchy", "aplicaciones"),
    ("Hyprland", "aplicaciones"),
    ("Spotify", "musica"),
    ("YouTube", "musica"),
    ("Samsung", "television"),
    ("Kendrick Lamar", "musica"),
    ("Bad Bunny", "musica"),
    ("Shakira", "musica"),
    ("Chrome", "aplicaciones"),
    ("WhatsApp", "aplicaciones"),
    ("RAM", "servidor"),
    ("CPU", "servidor"),
    ("Workspace", "aplicaciones"),
    ("Servidor", "servidor"),
]
PARTICIONES = ("entrenamiento", "validacion", "evaluacion")


def _patron(termino):
    return re.compile(r"(?<!\w)" + re.escape(plegar(termino)) + r"(?!\w)")


def _vacio():
    return {"ejemplos": 0, "ocurrencias": 0, "por_particion": {}}


def _sumar(destino, particion, ocurrencias, archivo, archivos):
    destino["ejemplos"] += 1
    destino["ocurrencias"] += ocurrencias
    bloque = destino["por_particion"].setdefault(particion, {"ejemplos": 0, "ocurrencias": 0})
    bloque["ejemplos"] += 1
    bloque["ocurrencias"] += ocurrencias
    archivos.add(archivo)


def contar_terminos(referencias, particiones=None, terminos=TERMINOS_PRIORITARIOS):
    """Recuento por término y categoría. `particiones` es {archivo: partición}."""
    particiones = dict(particiones or {})
    terminos = list(terminos)
    patrones = [(termino, categoria, _patron(termino)) for termino, categoria in terminos]
    presentes = []
    for p in [*PARTICIONES, *sorted(set(particiones.values()))]:
        if p not in presentes:
            presentes.append(p)
    por_termino = {termino: {"termino": termino, "categoria": categoria, **_vacio()}
                   for termino, categoria in terminos}
    archivos_por_termino = {termino: set() for termino, _ in terminos}
    por_categoria = {}
    for termino, categoria in terminos:
        bloque = por_categoria.setdefault(categoria, {"terminos": [], "ejemplos": 0, "ocurrencias": 0,
                                                      "por_particion": {}})
        if termino not in bloque["terminos"]:
            bloque["terminos"].append(termino)
    archivos_por_categoria = {categoria: set() for categoria in por_categoria}
    conteo_part = Counter()

    for ref in referencias:
        archivo = ref.get("archivo", "")
        particion = particiones.get(archivo, "sin_particion")
        if particion not in presentes:
            presentes.append(particion)
        conteo_part[particion] += 1
        plano = plegar(ref.get("texto") or "")
        for termino, categoria, patron in patrones:
            ocurrencias = len(patron.findall(plano))
            if not ocurrencias:
                continue
            _sumar(por_termino[termino], particion, ocurrencias, archivo, archivos_por_termino[termino])
            cat = por_categoria[categoria]
            # Para la categoría, los ejemplos son grabaciones únicas con algún término suyo.
            if archivo not in archivos_por_categoria[categoria]:
                _sumar(cat, particion, ocurrencias, archivo, archivos_por_categoria[categoria])
            else:
                cat["ocurrencias"] += ocurrencias
                bloque = cat["por_particion"].setdefault(particion, {"ejemplos": 0, "ocurrencias": 0})
                bloque["ocurrencias"] += ocurrencias

    def ordenar(bloque, archivos):
        bloque["por_particion"] = dict(sorted(bloque["por_particion"].items()))
        bloque["archivos"] = sorted(archivos)
        return bloque

    terminos_info = []
    for termino, categoria in terminos:
        info = por_termino[termino]
        for p in presentes:
            info["por_particion"].setdefault(p, {"ejemplos": 0, "ocurrencias": 0})
        info["por_particion"] = dict(sorted(info["por_particion"].items()))
        info["archivos"] = sorted(archivos_por_termino[termino])
        terminos_info.append(info)
    categorias_info = {}
    for categoria in sorted(por_categoria):
        cat = por_categoria[categoria]
        cat["terminos"] = sorted(cat["terminos"])
        for p in presentes:
            cat["por_particion"].setdefault(p, {"ejemplos": 0, "ocurrencias": 0})
        categorias_info[categoria] = ordenar(cat, archivos_por_categoria[categoria])
    total_por_particion = {p: conteo_part.get(p, 0) for p in presentes}
    return {
        "version": 1,
        "grabaciones": len(referencias),
        "particiones": total_por_particion,
        "terminos": terminos_info,
        "por_categoria": categorias_info,
        "terminos_sin_ejemplos": [t["termino"] for t in terminos_info if not t["ejemplos"]],
    }


def leer_referencias(directorio=DIR_CORPUS):
    directorio = Path(directorio)
    with open(directorio / "corpus.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def leer_particiones(directorio=DIR_CORPUS):
    ruta = Path(directorio) / "particiones.json"
    if not ruta.exists():
        return {}
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return {r["archivo"]: r["particion"] for r in datos.get("registros", [])}


def generar(directorio=DIR_CORPUS, terminos=TERMINOS_PRIORITARIOS):
    return contar_terminos(leer_referencias(directorio), leer_particiones(directorio), terminos)


def guardar(ruta, datos):
    ruta = Path(ruta)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resumen_texto(datos):
    lineas = [f"Grabaciones: {datos['grabaciones']}; particiones: {datos['particiones']}",
              "Categoría / término: ejemplos (ocurrencias) por partición"]
    for categoria, bloque in datos["por_categoria"].items():
        lineas.append(f"{categoria}: {bloque['ejemplos']} ejemplos ({bloque['ocurrencias']} ocurrencias)")
        for termino in bloque["terminos"]:
            info = next(t for t in datos["terminos"] if t["termino"] == termino)
            partes = "; ".join(f"{p}: {v['ejemplos']} ({v['ocurrencias']})"
                               for p, v in info["por_particion"].items()) or "sin ejemplos"
            lineas.append(f"  {termino}: {info['ejemplos']} ejemplos ({info['ocurrencias']} ocurrencias) | {partes}")
    if datos["terminos_sin_ejemplos"]:
        lineas.append("Sin ejemplos: " + ", ".join(datos["terminos_sin_ejemplos"]))
    return "\n".join(lineas)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cuenta los términos personales del corpus.")
    ap.add_argument("--directorio", default=str(DIR_CORPUS))
    ap.add_argument("--escribir", action="store_true", help="guardar terminos_personales.json")
    args = ap.parse_args(argv)
    datos = generar(args.directorio)
    if args.escribir:
        guardar(Path(args.directorio) / "terminos_personales.json", datos)
    print(resumen_texto(datos))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
