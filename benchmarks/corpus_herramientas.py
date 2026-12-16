"""E04: esquemas y corpus de ejecución de herramientas.

Extrae los esquemas vigentes de `tools.registry` y valida un corpus de casos con
herramienta y argumentos esperados, o con abstención. No ejecuta las herramientas
reales: el `EjecutorSimulado` solo registra llamadas y comprueba sus argumentos.

Uso:
    ./venv/bin/python -m benchmarks.corpus_herramientas --escribir
"""
import argparse
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CORPUS = RAIZ / "benchmarks" / "corpus" / "herramientas_ejecucion.json"
ESQUEMAS = RAIZ / "benchmarks" / "results" / "herramientas_esquemas.json"


def _normalizar(texto):
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", texto)).strip()


def esquemas_registro():
    """Esquemas activos (built-in + tools/mis_tools + tools.yaml), como lista ordenada."""
    import tools
    tools.load_user_tools()
    from tools.registry import get_tools
    return sorted(get_tools(), key=lambda s: s.get("function", {}).get("name", ""))


def _por_nombre(esquemas):
    return {s["function"]["name"]: s for s in esquemas}


def validar_argumentos(esquema, args):
    """Comprueba claves y tipos contra el esquema; no ejecuta el handler."""
    params = esquema.get("function", {}).get("parameters", {})
    propiedades = params.get("properties", {})
    for clave in args:
        if clave not in propiedades:
            raise ValueError(f"argumento no admitido: {clave}")
    for clave in params.get("required", []):
        if clave not in args:
            raise ValueError(f"falta el argumento requerido: {clave}")
    for clave, valor in args.items():
        tipo = propiedades[clave].get("type")
        if tipo == "string" and not isinstance(valor, str):
            raise ValueError(f"{clave} debe ser texto")
        if tipo == "integer" and (not isinstance(valor, int) or isinstance(valor, bool)):
            raise ValueError(f"{clave} debe ser entero")
        if tipo == "number" and (not isinstance(valor, (int, float)) or isinstance(valor, bool)):
            raise ValueError(f"{clave} debe ser número")
        if tipo == "boolean" and not isinstance(valor, bool):
            raise ValueError(f"{clave} debe ser booleano")


def validar_corpus(casos, esquemas, categorias=None, exigir_cobertura=True):
    """Valida cobertura, abstención, argumentos e independencia de los casos."""
    mapa = _por_nombre(esquemas)
    errores = []
    ids, textos = set(), set()
    cubiertas, abstenciones, por_categoria = set(), 0, Counter()
    for i, caso in enumerate(casos, 1):
        etiqueta = caso.get("id") or f"caso {i}"
        faltan = [c for c in ("id", "categoria", "texto", "esperado", "args", "abstencion")
                  if c not in caso]
        if faltan:
            errores.append(f"{etiqueta}: faltan campos {faltan}")
            continue
        if not isinstance(caso["id"], str) or not caso["id"].strip():
            errores.append(f"{etiqueta}: id vacío")
        elif caso["id"] in ids:
            errores.append(f"{etiqueta}: id repetido")
        else:
            ids.add(caso["id"])
        texto = _normalizar(caso["texto"])
        if not texto:
            errores.append(f"{etiqueta}: texto vacío")
        elif texto in textos:
            errores.append(f"{etiqueta}: texto repetido")
        else:
            textos.add(texto)
        if not isinstance(caso["categoria"], str) or not caso["categoria"].strip():
            errores.append(f"{etiqueta}: categoría vacía")
        elif categorias is not None and caso["categoria"] not in categorias:
            errores.append(f"{etiqueta}: categoría desconocida {caso['categoria']!r}")
        if not isinstance(caso["abstencion"], bool):
            errores.append(f"{etiqueta}: abstencion debe ser booleano")
            continue
        if not isinstance(caso["args"], dict):
            errores.append(f"{etiqueta}: args debe ser un objeto")
            continue
        if caso["abstencion"]:
            abstenciones += 1
            if caso["esperado"] is not None or caso["args"]:
                errores.append(f"{etiqueta}: una abstención no lleva herramienta ni argumentos")
        else:
            nombre = caso["esperado"]
            if nombre not in mapa:
                errores.append(f"{etiqueta}: herramienta desconocida {nombre!r}")
            else:
                try:
                    validar_argumentos(mapa[nombre], caso["args"])
                except ValueError as e:
                    errores.append(f"{etiqueta}: {e}")
                cubiertas.add(nombre)
        por_categoria[caso["categoria"]] += 1
    faltan_tools = sorted(set(mapa) - cubiertas)
    if exigir_cobertura and faltan_tools:
        errores.append(f"herramientas sin caso positivo: {faltan_tools}")
    if abstenciones == 0:
        errores.append("el corpus debe incluir al menos una abstención")
    if errores:
        raise ValueError("\n".join(errores))
    return {"casos": len(casos), "herramientas": len(cubiertas), "abstenciones": abstenciones,
            "por_categoria": dict(sorted(por_categoria.items()))}


def extraer_esquemas():
    esquemas = esquemas_registro()
    return {"version": 1, "total": len(esquemas), "esquemas": esquemas}


def cargar_corpus(ruta=CORPUS, esquemas=None):
    ruta = Path(ruta)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if datos.get("version") != 1 or datos.get("idioma") != "es-CO":
        raise ValueError("corpus de herramientas con versión o idioma no soportados")
    if esquemas is None:
        esquemas = esquemas_registro()
    resumen = validar_corpus(datos.get("casos", []), esquemas, set(datos.get("categorias", [])))
    return {"meta": {"idioma": "es-CO", "descripcion": datos.get("descripcion", ""),
                     "comparacion_args": datos.get("comparacion_args", "subconjunto")},
            "casos": datos.get("casos", []), "resumen": resumen}


class EjecutorSimulado:
    """Registra llamadas en memoria y valida argumentos; nunca llama a un handler real."""

    def __init__(self, esquemas=None):
        self.esquemas = _por_nombre(esquemas if esquemas is not None else esquemas_registro())
        self.llamadas = []

    def ejecutar(self, nombre, args=None):
        if nombre not in self.esquemas:
            raise ValueError(f"herramienta desconocida: {nombre}")
        args = dict(args or {})
        validar_argumentos(self.esquemas[nombre], args)
        self.llamadas.append({"herramienta": nombre, "args": args})
        return {"simulado": True, "herramienta": nombre}


def guardar_esquemas(ruta=ESQUEMAS):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(extraer_esquemas(), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Valida el corpus de herramientas de E04.")
    ap.add_argument("--corpus", default=str(CORPUS))
    ap.add_argument("--esquemas", default=str(ESQUEMAS))
    ap.add_argument("--escribir", action="store_true", help="guardar la instantánea de esquemas")
    args = ap.parse_args(argv)
    try:
        corpus = cargar_corpus(args.corpus)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f"ERROR: {e}")
        return 1
    if args.escribir:
        guardar_esquemas(args.esquemas)
    r = corpus["resumen"]
    print(f"Casos: {r['casos']}; herramientas cubiertas: {r['herramientas']}; "
          f"abstenciones: {r['abstenciones']}")
    print(f"Categorías: {r['por_categoria']}")
    print(f"Esquemas: {len(esquemas_registro())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
