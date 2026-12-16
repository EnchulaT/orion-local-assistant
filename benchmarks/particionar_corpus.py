"""C02: particiones estables del corpus por sesión y contenido.

- La sesión se lee de la columna `sesion` de corpus.csv; si falta (las 50 tomas
  iniciales), se deriva de la fecha de modificación del WAV y queda fijada en el
  manifiesto `particiones.json`.
- La huella es el SHA-256 de las muestras PCM. Si dos archivos tienen el mismo
  contenido, la construcción/actualización falla antes de asignar particiones.
- Una sesión nunca se reparte entre particiones. Las sesiones existentes conservan
  su partición; las nuevas se asignan de forma determinista con la semilla.

Uso:
    ./venv/bin/python -m benchmarks.particionar_corpus --inicial --escribir
    ./venv/bin/python -m benchmarks.particionar_corpus --escribir   # agrega tomas nuevas
"""
import argparse
import csv
import hashlib
import json
import os
import wave
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_CORPUS = RAIZ / "benchmarks" / "corpus"
MANIFIESTO = "particiones.json"
PARTICIONES = ("entrenamiento", "validacion", "evaluacion")
SEMILLA = "orion-c02-v1"


def huella_audio(ruta):
    """Huella del contenido PCM (no de los metadatos ni del nombre del archivo)."""
    with wave.open(str(ruta), "rb") as w:
        pcm = w.readframes(w.getnframes())
    return "sha256:" + hashlib.sha256(pcm).hexdigest()


def sesion_de(fila, ruta):
    """Sesión explícita de corpus.csv o, para las tomas antiguas, fecha de modificación."""
    explicita = (fila.get("sesion") or "").strip()
    if explicita:
        return explicita
    return "mtime-" + datetime.fromtimestamp(ruta.stat().st_mtime).strftime("%Y%m%dT%H%M%S")


def asignar_particion(sesion, semilla=SEMILLA):
    """Asignación determinista y estable de una sesión nueva (70/15/15)."""
    valor = int(hashlib.sha256(f"{semilla}:{sesion}".encode("utf-8")).hexdigest()[:8], 16) % 100
    if valor < 70:
        return "entrenamiento"
    if valor < 85:
        return "validacion"
    return "evaluacion"


def leer_referencias(ruta_csv):
    with open(ruta_csv, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        if not {"archivo", "texto", "tipo"} <= set(lector.fieldnames or ()):
            raise ValueError("corpus.csv no tiene las columnas archivo, texto y tipo")
        return list(lector)


def entradas_de_corpus(directorio=DIR_CORPUS):
    directorio = Path(directorio)
    entradas = []
    for fila in leer_referencias(directorio / "corpus.csv"):
        ruta = directorio / fila["archivo"]
        if not ruta.is_file():
            raise FileNotFoundError(f"falta el WAV {fila['archivo']}")
        entradas.append({"archivo": fila["archivo"], "sesion": sesion_de(fila, ruta),
                         "huella": huella_audio(ruta)})
    return sorted(entradas, key=lambda e: e["archivo"])


def _comprobar_unicos(registros):
    archivos, huellas = {}, {}
    for r in registros:
        archivo, huella = r["archivo"], r["huella"]
        if archivo in archivos:
            raise ValueError(f"archivo repetido en el corpus: {archivo}")
        if huella in huellas:
            raise ValueError(f"contenido de audio repetido: {archivo} y {huellas[huella]}")
        archivos[archivo] = huella
        huellas[huella] = archivo


def construir_particiones(entradas, fijas=None, semilla=SEMILLA):
    """Asigna cada sesión completa a una partición; las fijas permiten el arranque inicial."""
    _comprobar_unicos(entradas)
    fijas = dict(fijas or {})
    for sesion, particion in fijas.items():
        if particion not in PARTICIONES:
            raise ValueError(f"partición desconocida para {sesion}: {particion}")
    sesiones = defaultdict(list)
    for e in entradas:
        sesiones[e["sesion"]].append(e)
    registros = []
    for sesion in sorted(sesiones):
        particion = fijas.get(sesion, asignar_particion(sesion, semilla))
        for e in sesiones[sesion]:
            registros.append({**e, "particion": particion})
    return sorted(registros, key=lambda r: r["archivo"])


def validar_particiones(registros):
    """Falla si un archivo, contenido o sesión aparece en más de una partición."""
    _comprobar_unicos(registros)
    por_sesion = {}
    for r in registros:
        if r["particion"] not in PARTICIONES:
            raise ValueError(f"partición desconocida: {r['particion']}")
        anterior = por_sesion.get(r["sesion"])
        if anterior is not None and anterior != r["particion"]:
            raise ValueError(f"la sesión {r['sesion']} está en dos particiones: {anterior} y {r['particion']}")
        por_sesion[r["sesion"]] = r["particion"]
    return {
        "total": len(registros),
        "por_particion": dict(sorted(Counter(r["particion"] for r in registros).items())),
        "sesiones": dict(sorted(por_sesion.items())),
    }


def cargar_manifiesto(ruta):
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return datos.get("registros", [])


def guardar_manifiesto(ruta, registros):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(json.dumps({"version": 1, "semilla": SEMILLA, "registros": registros},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ruta)


def agregar_entradas(existentes, nuevas, semilla=SEMILLA):
    """Conserva las particiones existentes y asigna solo las sesiones nuevas."""
    registros = [dict(r) for r in existentes]
    _comprobar_unicos([*registros, *nuevas])
    particion_sesion = {r["sesion"]: r["particion"] for r in registros}
    for e in sorted(nuevas, key=lambda x: x["archivo"]):
        sesion = e["sesion"]
        if sesion not in particion_sesion:
            particion_sesion[sesion] = asignar_particion(sesion, semilla)
        registros.append({**e, "particion": particion_sesion[sesion]})
    validar_particiones(registros)
    return sorted(registros, key=lambda r: r["archivo"])


def actualizar_desde_corpus(directorio=DIR_CORPUS, ruta_manifiesto=None, inicial=False, semilla=SEMILLA):
    directorio = Path(directorio)
    ruta_manifiesto = Path(ruta_manifiesto) if ruta_manifiesto else directorio / MANIFIESTO
    entradas = entradas_de_corpus(directorio)
    existentes = cargar_manifiesto(ruta_manifiesto)
    if existentes:
        por_archivo = {r["archivo"]: r for r in existentes}
        for e in entradas:
            if e["archivo"] in por_archivo and por_archivo[e["archivo"]]["huella"] != e["huella"]:
                raise ValueError(f"el audio cambió desde el manifiesto: {e['archivo']}")
        nuevas = [e for e in entradas if e["archivo"] not in por_archivo]
        registros = agregar_entradas(existentes, nuevas, semilla)
    else:
        if not inicial:
            raise ValueError("no hay manifiesto; usa --inicial para crear el primero")
        fijas = {e["sesion"]: "entrenamiento" for e in entradas}
        registros = construir_particiones(entradas, fijas=fijas, semilla=semilla)
    resumen = validar_particiones(registros)
    return registros, resumen


def main(argv=None):
    ap = argparse.ArgumentParser(description="Asigna y valida particiones estables del corpus.")
    ap.add_argument("--directorio", default=str(DIR_CORPUS))
    ap.add_argument("--manifiesto", default=None)
    ap.add_argument("--semilla", default=SEMILLA)
    ap.add_argument("--inicial", action="store_true", help="crear el manifiesto con las sesiones actuales en entrenamiento")
    ap.add_argument("--escribir", action="store_true", help="guardar particiones.json")
    args = ap.parse_args(argv)
    try:
        registros, resumen = actualizar_desde_corpus(args.directorio, args.manifiesto, args.inicial,
                                                     args.semilla)
    except (ValueError, FileNotFoundError, OSError) as e:
        print(f"ERROR: {e}")
        return 1
    if args.escribir:
        guardar_manifiesto(args.manifiesto or Path(args.directorio) / MANIFIESTO, registros)
    print(f"Archivos: {resumen['total']}; particiones: {resumen['por_particion']}")
    print(f"Sesiones: {len(resumen['sesiones'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
