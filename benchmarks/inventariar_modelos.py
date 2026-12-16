"""E01: inventario local de modelos, metadatos y resultados de benchmarks.

No descarga nada. Recorre `models/` (sin entrar en entornos virtuales, `.git`,
`__pycache__` ni `site-packages`), registra tamaño, fecha, formato y SHA-256 de los
artefactos, y detecta archivos idénticos y variantes por nombre (`.anterior`,
`.antes-FECHA`). También lista `benchmarks/results/` con tipo, tamaño y título.

Uso:
    ./venv/bin/python -m benchmarks.inventariar_modelos --escribir
    ./venv/bin/python -m benchmarks.inventariar_modelos --sin-huella
"""
import argparse
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_MODELOS = RAIZ / "models"
DIR_RESULTADOS = RAIZ / "benchmarks" / "results"
SALIDA = DIR_RESULTADOS / "inventario_modelos.json"
EXTENSIONES = {".gguf", ".safetensors", ".pt", ".pth", ".onnx", ".npz", ".npy", ".bin",
               ".json", ".txt", ".md"}
PESOS = {".gguf", ".safetensors", ".pt", ".pth", ".onnx", ".npz", ".npy", ".bin"}
_REVISION = re.compile(r"^(?P<base>.+?)(?P<rev>\.anterior|\.antes-[^.]+)$")


def _carpeta_excluida(nombre):
    return nombre in {"__pycache__", ".git", "site-packages"} or nombre.startswith(("venv", ".venv"))


def _iterar_archivos(directorio, extensiones=None):
    for actual, carpetas, archivos in os.walk(directorio):
        carpetas[:] = sorted(c for c in carpetas if not _carpeta_excluida(c))
        for archivo in sorted(archivos):
            ruta = Path(actual) / archivo
            if extensiones is None or ruta.suffix.lower() in extensiones:
                yield ruta


def sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def _grupo(rel):
    nombre = rel.name.lower()
    texto = rel.as_posix().lower()
    if nombre.startswith("wakeword"):
        return "wakeword"
    if "sherpa-onnx" in texto:
        return "stt"
    if texto.startswith("llm/"):
        return "llm"
    if texto.startswith("tts/"):
        return "tts"
    if texto.startswith("vc/"):
        return "vc"
    if texto.startswith("hablante/"):
        return "hablante"
    if "silero_vad" in nombre:
        return "vad"
    if "smart-turn" in nombre:
        return "turno"
    if texto.startswith("voces/"):
        return "voces"
    return "otros"


def _ruta_legible(ruta):
    try:
        return ruta.relative_to(RAIZ).as_posix()
    except ValueError:
        return ruta.as_posix()


def _variante(rel):
    m = _REVISION.match(rel.stem)
    if not m:
        return rel, "actual"
    base = rel.with_name(m["base"] + rel.suffix)
    return base, m["rev"].lstrip(".")


def inventariar_modelos(directorio=DIR_MODELOS, con_huella=True):
    directorio = Path(directorio)
    registros = []
    for ruta in _iterar_archivos(directorio, EXTENSIONES):
        rel = ruta.relative_to(directorio)
        sello = datetime.fromtimestamp(ruta.stat().st_mtime).astimezone().isoformat(timespec="seconds")
        base, revision = _variante(rel)
        registro = {
            "ruta": _ruta_legible(ruta),
            "grupo": _grupo(rel),
            "tipo": "pesos" if ruta.suffix.lower() in PESOS else "metadato",
            "formato": ruta.suffix.lower().lstrip("."),
            "bytes": ruta.stat().st_size,
            "modificado": sello,
            "revision": revision,
            "base": base.as_posix(),
            "sha256": sha256_archivo(ruta) if con_huella else None,
        }
        registros.append(registro)
    duplicados = {}
    for r in registros:
        if r["sha256"]:
            duplicados.setdefault(r["sha256"], []).append(r["ruta"])
    duplicados = [sorted(v) for v in duplicados.values() if len(v) > 1]
    bases = {}
    bases_con_variante = {r["base"] for r in registros if r["revision"] != "actual"}
    for r in registros:
        if r["revision"] != "actual" or r["base"] in bases_con_variante:
            bases.setdefault(r["base"], []).append(r["ruta"])
    variantes = [{"base": base, "archivos": sorted(rutas)} for base, rutas in sorted(bases.items())
                 if len(rutas) > 1]
    return {
        "artefactos": registros,
        "duplicados_sha256": duplicados,
        "variantes": variantes,
        "totales": {
            "archivos": len(registros),
            "pesos": sum(1 for r in registros if r["tipo"] == "pesos"),
            "metadatos": sum(1 for r in registros if r["tipo"] == "metadato"),
            "bytes": sum(r["bytes"] for r in registros),
        },
    }


def _titulo(ruta):
    try:
        if ruta.suffix.lower() == ".md":
            with open(ruta, encoding="utf-8", errors="ignore") as f:
                for _ in range(20):
                    linea = f.readline()
                    if not linea:
                        break
                    if linea.lstrip().startswith("#"):
                        return linea.strip().lstrip("#").strip()[:120]
        elif ruta.suffix.lower() == ".csv":
            with open(ruta, encoding="utf-8", errors="ignore") as f:
                return f.readline().strip()[:120]
    except OSError:
        pass
    return ""


def inventariar_resultados(directorio=DIR_RESULTADOS):
    directorio = Path(directorio)
    registros = []
    if not directorio.exists():
        return registros
    for ruta in _iterar_archivos(directorio):
        if ruta.name == SALIDA.name and ruta.parent == directorio:
            continue
        registros.append({
            "ruta": _ruta_legible(ruta),
            "bytes": ruta.stat().st_size,
            "modificado": datetime.fromtimestamp(ruta.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
            "tipo": ruta.suffix.lower().lstrip("."),
            "titulo": _titulo(ruta),
        })
    return registros


def generar(con_huella=True):
    modelos = inventariar_modelos(DIR_MODELOS, con_huella=con_huella)
    resultados = inventariar_resultados(DIR_RESULTADOS)
    return {
        "version": 1,
        "generado": datetime.now().astimezone().isoformat(timespec="seconds"),
        "modelos": modelos,
        "resultados": resultados,
    }


def guardar(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Inventario local de modelos y resultados de benchmarks.")
    ap.add_argument("--sin-huella", action="store_true", help="no calcular SHA-256 de los artefactos")
    ap.add_argument("--escribir", action="store_true", help="guardar benchmarks/results/inventario_modelos.json")
    args = ap.parse_args(argv)
    datos = generar(con_huella=not args.sin_huella)
    if args.escribir:
        guardar(SALIDA, datos)
    m = datos["modelos"]
    print(f"Modelos/metadatos: {m['totales']['archivos']} archivos "
          f"({m['totales']['pesos']} de pesos, {m['totales']['metadatos']} de metadatos); "
          f"{m['totales']['bytes'] / 1024 ** 3:.1f} GiB")
    print(f"Duplicados exactos por SHA-256: {len(m['duplicados_sha256'])}; "
          f"variantes por nombre: {len(m['variantes'])}")
    print(f"Resultados inventariados: {len(datos['resultados'])}")
    for v in m["variantes"]:
        print("  variante:", v["base"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
