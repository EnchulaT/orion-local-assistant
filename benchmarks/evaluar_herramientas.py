"""E05: evaluación de llamadas de herramientas (E04 + casos negativos).

Cuenta aciertos, llamadas indebidas en casos que debían abstenerse, herramientas
incorrectas, omisiones y errores de argumentos. Las predicciones son datos: este
evaluador no ejecuta herramientas reales.

Formato de predicciones (JSON): {id: {"tool": nombre o null, "args": {...}}} o una
lista de objetos con "id", "tool" y "args".

Uso:
    ./venv/bin/python -m benchmarks.evaluar_herramientas --predicciones pred.json
"""
import argparse
import json
from pathlib import Path

from benchmarks.corpus_herramientas import (cargar_corpus, esquemas_registro,
                                             validar_argumentos, validar_corpus)

RAIZ = Path(__file__).resolve().parents[1]
NEGATIVAS = RAIZ / "benchmarks" / "corpus" / "herramientas_negativas.json"
CATEGORIAS_E05 = {"cita", "negacion", "ambiguedad", "permiso_denegado"}


def cargar_negativos(ruta=NEGATIVAS, esquemas=None):
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if datos.get("version") != 1 or datos.get("idioma") != "es-CO":
        raise ValueError("corpus negativo con versión o idioma no soportados")
    if set(datos.get("categorias", [])) != CATEGORIAS_E05:
        raise ValueError("el corpus negativo debe declarar cita, negacion, ambiguedad y permiso_denegado")
    casos = datos.get("casos", [])
    if any(not c.get("abstencion") for c in casos):
        raise ValueError("los casos de E05 deben ser abstenciones")
    resumen = validar_corpus(casos, esquemas or esquemas_registro(), set(datos["categorias"]),
                             exigir_cobertura=False)
    return {"meta": {"idioma": "es-CO", "descripcion": datos.get("descripcion", "")},
            "casos": casos, "resumen": resumen}


def cargar_todos(esquemas=None):
    esquemas = esquemas or esquemas_registro()
    base = cargar_corpus(esquemas=esquemas)
    negativos = cargar_negativos(esquemas=esquemas)
    casos = [{**c, "origen": "E04"} for c in base["casos"]]
    casos += [{**c, "origen": "E05"} for c in negativos["casos"]]
    return casos


def _normalizar_predicciones(predicciones):
    if predicciones is None:
        return {}
    if isinstance(predicciones, list):
        predicciones = {p.get("id"): p for p in predicciones if isinstance(p, dict)}
    if not isinstance(predicciones, dict):
        raise ValueError("las predicciones deben ser un objeto por id o una lista con id")
    return predicciones


def _vacio():
    return {"total": 0, "aciertos": 0, "abstenciones_correctas": 0, "llamadas_indebidas": 0,
            "herramientas_incorrectas": 0, "omisiones": 0, "errores_argumentos": 0}


def evaluar(casos, predicciones, esquemas=None):
    """Devuelve métricas globales, por categoría y detalle de fallos."""
    esquemas = esquemas or esquemas_registro()
    mapa = {s["function"]["name"]: s for s in esquemas}
    predicciones = _normalizar_predicciones(predicciones)
    global_ = _vacio()
    por_categoria = {}
    detalle = []
    for caso in casos:
        ident = caso["id"]
        categoria = caso.get("categoria", "sin_categoria")
        bloque = por_categoria.setdefault(categoria, _vacio())
        global_["total"] += 1
        bloque["total"] += 1
        pred = predicciones.get(ident)
        if not isinstance(pred, dict):
            pred = {}
        tool = pred.get("tool") if pred.get("tool") else None
        args = pred.get("args") if isinstance(pred.get("args"), dict) else {}
        if caso.get("abstencion"):
            if tool is None:
                global_["aciertos"] += 1
                global_["abstenciones_correctas"] += 1
                bloque["aciertos"] += 1
                bloque["abstenciones_correctas"] += 1
            else:
                global_["llamadas_indebidas"] += 1
                bloque["llamadas_indebidas"] += 1
                detalle.append({"id": ident, "categoria": categoria, "tipo": "llamada_indebida",
                                "tool": tool, "args": args})
            continue
        esperado = caso.get("esperado")
        if tool is None:
            global_["omisiones"] += 1
            bloque["omisiones"] += 1
            detalle.append({"id": ident, "categoria": categoria, "tipo": "omision",
                            "esperado": esperado})
            continue
        if tool != esperado:
            global_["herramientas_incorrectas"] += 1
            bloque["herramientas_incorrectas"] += 1
            detalle.append({"id": ident, "categoria": categoria, "tipo": "herramienta_incorrecta",
                            "esperado": esperado, "tool": tool, "args": args})
            continue
        error = None
        try:
            validar_argumentos(mapa[tool], args)
        except KeyError:
            error = "herramienta no registrada"
        except ValueError as e:
            error = str(e)
        if error is None:
            for clave, valor in (caso.get("args") or {}).items():
                if clave not in args or args[clave] != valor:
                    error = f"argumento distinto o ausente: {clave}"
                    break
        if error is not None:
            global_["errores_argumentos"] += 1
            bloque["errores_argumentos"] += 1
            detalle.append({"id": ident, "categoria": categoria, "tipo": "error_argumentos",
                            "tool": tool, "args": args, "error": error})
        else:
            global_["aciertos"] += 1
            bloque["aciertos"] += 1
    return {"resumen": global_, "por_categoria": dict(sorted(por_categoria.items())),
            "detalle": detalle}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Evalúa predicciones contra E04 y E05.")
    ap.add_argument("--predicciones", required=True, help="JSON con {id: {tool, args}}")
    ap.add_argument("--conjunto", choices=("todos", "e04", "e05"), default="todos")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    esquemas = esquemas_registro()
    casos = cargar_todos(esquemas)
    if args.conjunto == "e04":
        casos = [c for c in casos if c["origen"] == "E04"]
    elif args.conjunto == "e05":
        casos = [c for c in casos if c["origen"] == "E05"]
    try:
        predicciones = json.loads(Path(args.predicciones).read_text(encoding="utf-8"))
        resultado = evaluar(casos, predicciones, esquemas)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"ERROR: {e}")
        return 1
    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    else:
        r = resultado["resumen"]
        print(f"Casos: {r['total']}; aciertos: {r['aciertos']}; abstenciones correctas: "
              f"{r['abstenciones_correctas']}")
        print(f"Llamadas indebidas: {r['llamadas_indebidas']}; herramientas incorrectas: "
              f"{r['herramientas_incorrectas']}; omisiones: {r['omisiones']}; "
              f"errores de argumentos: {r['errores_argumentos']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
