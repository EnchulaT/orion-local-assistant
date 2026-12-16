"""E03: corpus conversacional independiente de Orión.

Lee dos archivos separados (`charla_ajuste.json` y `charla_evaluacion.json`),
comprueba que los diálogos estén etiquetados por tema y contexto, que las
particiones no compartan mensajes de usuario y que las etiquetas sean coherentes.
No usa conversaciones reales ni ejecuta modelos.

Uso:
    ./venv/bin/python -m benchmarks.corpus_charla
"""
import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_CORPUS = RAIZ / "benchmarks" / "corpus"
ARCHIVOS = {"ajuste": "charla_ajuste.json", "evaluacion": "charla_evaluacion.json"}
PARTICIONES = ("ajuste", "evaluacion")
ROLES = ("usuario", "asistente")


def normalizar(texto):
    """Minúsculas, sin tildes ni signos, para comparar mensajes con tolerancia razonable."""
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", texto)).strip()


def cargar_archivo(ruta, particion):
    ruta = Path(ruta)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if datos.get("version") != 1:
        raise ValueError(f"{ruta.name}: versión de corpus no soportada")
    if datos.get("particion") != particion:
        raise ValueError(f"{ruta.name}: la partición declarada no es {particion}")
    if datos.get("idioma") != "es-CO":
        raise ValueError(f"{ruta.name}: el idioma debe ser es-CO")
    return datos


def cargar_corpus(directorio=DIR_CORPUS):
    directorio = Path(directorio)
    dialogos, metadatos = [], []
    for particion, nombre in ARCHIVOS.items():
        datos = cargar_archivo(directorio / nombre, particion)
        metadatos.append(datos)
        for dialogo in datos.get("dialogos", []):
            dialogos.append({**dialogo, "particion": particion})
    for campo in ("temas", "contextos"):
        valores = [m.get(campo) for m in metadatos]
        if any(v != valores[0] for v in valores):
            raise ValueError(f"los archivos de ajuste y evaluación no comparten {campo}")
    meta = {
        "idioma": "es-CO",
        "temas": list(metadatos[0].get("temas", [])),
        "contextos": dict(metadatos[0].get("contextos", {})),
    }
    return {"meta": meta, "dialogos": dialogos,
            "resumen": validar_corpus(dialogos, meta["temas"], meta["contextos"])}


def validar_corpus(dialogos, temas=None, contextos=None):
    errores = []
    ids, usuarios = {}, {}
    por_particion, por_tema, por_contexto = Counter(), Counter(), Counter()
    for i, d in enumerate(dialogos, 1):
        etiqueta = d.get("id") or f"diálogo {i}"
        faltan = [c for c in ("id", "tema", "contexto", "particion", "historial", "hechos",
                              "criterios", "evitar") if c not in d]
        if faltan:
            errores.append(f"{etiqueta}: faltan campos {faltan}")
            continue
        if not isinstance(d["id"], str) or not d["id"].strip():
            errores.append(f"{etiqueta}: id vacío")
        elif d["id"] in ids:
            errores.append(f"{etiqueta}: id repetido")
        else:
            ids[d["id"]] = i
        if d["particion"] not in PARTICIONES:
            errores.append(f"{etiqueta}: partición desconocida {d['particion']!r}")
        if not isinstance(d["tema"], str) or not d["tema"].strip():
            errores.append(f"{etiqueta}: tema vacío")
        if not isinstance(d["contexto"], str) or not d["contexto"].strip():
            errores.append(f"{etiqueta}: contexto vacío")
        if temas is not None and d["tema"] not in temas:
            errores.append(f"{etiqueta}: tema no listado {d['tema']!r}")
        if contextos is not None and d["contexto"] not in contextos:
            errores.append(f"{etiqueta}: contexto no listado {d['contexto']!r}")
        for campo in ("hechos", "criterios", "evitar"):
            if not isinstance(d[campo], list) or not d[campo]:
                errores.append(f"{etiqueta}: {campo} debe ser una lista no vacía")
            elif not all(isinstance(x, str) and x.strip() for x in d[campo]):
                errores.append(f"{etiqueta}: {campo} tiene entradas vacías")
        hist = d["historial"]
        if not isinstance(hist, list) or len(hist) < 2:
            errores.append(f"{etiqueta}: el historial debe tener al menos dos mensajes")
            continue
        roles = [m.get("rol") for m in hist] if all(isinstance(m, dict) for m in hist) else []
        if roles != [ROLES[i % 2] for i in range(len(roles))]:
            errores.append(f"{etiqueta}: los roles deben alternar usuario/asistente y abrir con usuario")
        if roles and roles[-1] != "usuario":
            errores.append(f"{etiqueta}: el último mensaje debe ser del usuario")
        for m in hist:
            if not isinstance(m, dict) or m.get("rol") not in ROLES or not str(m.get("texto", "")).strip():
                errores.append(f"{etiqueta}: mensaje incompleto")
                continue
            if m["rol"] == "usuario":
                clave = normalizar(m["texto"])
                if clave in usuarios:
                    errores.append(f"{etiqueta}: mensaje de usuario repetido con {usuarios[clave]}")
                else:
                    usuarios[clave] = etiqueta
        por_particion[d["particion"]] += 1
        por_tema[d["tema"]] += 1
        por_contexto[d["contexto"]] += 1
    if set(por_particion) - set(PARTICIONES):
        errores.append("hay particiones desconocidas")
    if any(por_particion.get(p, 0) == 0 for p in PARTICIONES):
        errores.append("las particiones ajuste y evaluacion deben tener diálogos")
    if errores:
        raise ValueError("\n".join(errores))
    return {"dialogos": len(dialogos), "por_particion": dict(sorted(por_particion.items())),
            "por_tema": dict(sorted(por_tema.items())),
            "por_contexto": dict(sorted(por_contexto.items())),
            "mensajes_usuario": len(usuarios)}


def por_particion(dialogos, nombre):
    return [d for d in dialogos if d.get("particion") == nombre]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Valida el corpus conversacional de E03.")
    ap.add_argument("--directorio", default=str(DIR_CORPUS))
    args = ap.parse_args(argv)
    try:
        corpus = cargar_corpus(args.directorio)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f"ERROR: {e}")
        return 1
    mostrar = corpus["resumen"]
    print(f"Diálogos: {mostrar['dialogos']} ({mostrar['por_particion']}); "
          f"{mostrar['mensajes_usuario']} mensajes de usuario únicos")
    print(f"Temas: {mostrar['por_tema']}")
    print(f"Contextos: {mostrar['por_contexto']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
