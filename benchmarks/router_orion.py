"""Evalúa en seco el router y los atajos. No ejecuta herramientas ni imprime frases."""
import ast
import argparse
import csv
import json
import os
import statistics
import sys
from pathlib import Path
from collections import Counter

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))


def casos():
    # benchmark_tools carga la memoria personal al importar. Solo hacen falta las etiquetas.
    arbol = ast.parse((RAIZ / "benchmarks/benchmark_tools.py").read_text())
    for nodo in arbol.body:
        if isinstance(nodo, ast.Assign) and getattr(nodo.targets[0], "id", "") == "TEST_CASES":
            for frase, nombre, _ in ast.literal_eval(nodo.value):
                yield frase, nombre
    privado = RAIZ / "benchmarks/privado/casos_tools_logs.json"
    if privado.exists():
        for fila in json.loads(privado.read_text()):
            yield fila["texto"], fila["tool"]


def casos_orion(reserva=False):
    archivo = "orion_reserva.tsv" if reserva else "orion.tsv"
    with (RAIZ / "benchmarks/corpus" / archivo).open(encoding="utf-8") as f:
        yield from csv.DictReader(f, delimiter="\t")


# Comprobación separada de la clasificación. No se ejecutan las acciones.
ARGUMENTOS = {
    "121": {"seconds": 300}, "122": {"seconds": 20}, "123": {"seconds": 600},
    "124": {"seconds": 60}, "125": {"expression": "45*12"},
}


def evaluar(frase, cfg, elegir, argumentos=None):
    """Evaluación que acaba antes del LLM generalista y de las herramientas."""
    import tools
    registro = tools.registry
    if registro.es_mencion(frase):
        return "sin_tool"
    if len(tools.partir_ordenes(frase)) > 1:
        acciones = tools.match_varios_con(frase, elegir, cfg)
        if not acciones:
            return "incompleta"
    else:
        accion = tools.match_shortcut(frase, cfg) or elegir(frase)
        if not accion:
            return "sin_tool" if accion is None else "sin_resolver"
        acciones = [(*accion, frase)]
    finales = [registro.accion_final(*a) for a in acciones]
    if argumentos is not None and len(finales) == 1:
        argumentos.update(finales[0][1])
    return "+".join(nombre for nombre, _ in finales)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", action="store_true", help="evalúa los 200 textos, no los casos históricos")
    ap.add_argument("--reserva", action="store_true", help="evalúa las variantes de control")
    ap.add_argument("--atajos", action="store_true", help="sin arrancar el modelo")
    args = ap.parse_args()
    os.chdir(RAIZ)
    import tools
    from core.config import load_config
    from core.recursos import memoria
    from llm.router_fg import RouterFG
    cfg = dict(load_config(), llamacpp_puerto=18361)
    tools.load_user_tools(cfg)
    activos = {t["function"]["name"] for t in tools.get_tools()}
    router = None if args.atajos else RouterFG(cfg, cfg["router_gguf"], cfg["router_metricas"])
    tiempos = []
    inactivas = Counter()
    def elegir(texto):
        if not router:
            return None
        nombre, parametros, tiempo = router.elegir(texto)
        tiempos.append(tiempo)
        if not nombre:
            return None
        if nombre not in activos:
            inactivas[nombre] += 1
            return False
        return tools.registry.validar_propuesta(nombre, parametros, texto, tools.get_tools())
    aciertos = conjunto = desconocidas = 0
    try:
        if router:
            router.elegir("hola")
        if args.corpus or args.reserva or not router:
            n = verificados = correctos = 0
            for fila in casos_orion(args.reserva):
                texto = " ".join(fila["texto"].replace("…", " ").split())
                argumentos = {}
                prediccion = evaluar(texto, cfg, elegir, argumentos)
                if fila["id"] in ARGUMENTOS:
                    verificados += 1
                    if prediccion == fila["esperado"] and ARGUMENTOS[fila["id"]].items() <= argumentos.items():
                        correctos += 1
                    else:
                        print(f"{fila['id']} argumentos ausentes o incorrectos")
                n += 1
                if prediccion == fila["esperado"]:
                    aciertos += 1
                else:
                    print(f"{fila['id']} {fila['esperado']} → {prediccion}")
            if verificados:
                print(f"Argumentos de temporizadores y cálculo {correctos}/{verificados}")
            print(f"Coincidencias {aciertos}/{n}, usos de router {len(tiempos)}, inactivas {sum(inactivas.values())}")
            return
        for frase, esperado in casos():
            nombre, _, tiempo = router.elegir(frase)
            tiempos.append(tiempo)
            aciertos += nombre == esperado
            desconocidas += bool(nombre and nombre not in activos)
            if nombre and nombre not in activos:
                inactivas[(nombre, esperado)] += 1
            atajo = tools.match_shortcut(frase, cfg)
            elegido = atajo[0] if atajo else nombre
            conjunto += elegido == esperado
        print(f"FunctionGemma {aciertos}/{len(tiempos)}, herramientas inactivas {desconocidas}, "
              f"atajo + router {conjunto}/{len(tiempos)}, mediana {statistics.median(tiempos):.3f} s")
        print(memoria(router.servidor.proceso.pid))
        print("Inactivas y etiqueta histórica", dict(inactivas))
    finally:
        if router:
            router.detener()


if __name__ == "__main__":
    main()
