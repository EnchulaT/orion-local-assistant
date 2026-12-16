#!/usr/bin/env python3
"""Router de tools (llm/router.py) sin LLM: ¿acierta qué tool pide cada frase en español?

Casos: los 15 de benchmark_tools.py + (si existe) benchmarks/privado/casos_tools_logs.json, frases
reales de los logs etiquetadas a mano (privado: no se commitea). Dos variantes de ejemplos:
  base        descripciones + atajos + few-shots (lo que BMO ya trae)
  base+logs   + lo aprendido de logs/*.log (atajos y llamadas no corregidas), quitando las frases
              que están en los casos para no evaluar con lo mismo que se aprendió.
Métricas: top-1 (con «sin tool» como clase), recall@3 en los casos con tool, y el «atajo
aprendido»: si el mejor parecido pasa un umbral, ¿cuántos casos cubre y con qué precisión?

Uso:
    ./venv/bin/python benchmarks/benchmark_router.py > benchmarks/results/router.md
"""
import contextlib
import glob
import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

CASOS_PRIVADOS = RAIZ / "benchmarks" / "privado" / "casos_tools_logs.json"


def casos():
    with contextlib.redirect_stdout(sys.stderr):
        from benchmarks.benchmark_tools import TEST_CASES
    lista = [(t, tool, "benchmark_tools") for t, tool, _ in TEST_CASES]
    if CASOS_PRIVADOS.exists():
        lista += [(c["texto"], c["tool"], "logs") for c in json.loads(CASOS_PRIVADOS.read_text())]
    return lista


def preparar():
    os.chdir(RAIZ)
    from core.config import load_config
    from llm.contexto import preparar_llm
    config = load_config("config.json")
    with contextlib.redirect_stdout(sys.stderr):
        tools, few_shot, _ = preparar_llm(config)
    return tools, few_shot


def evaluar(r, lista):
    top1 = rec3 = con_tool = 0
    puntajes, tiempos = [], []
    for texto, esperado, _ in lista:
        t0 = time.perf_counter()
        orden = r.ordenar(texto, k=3)
        tiempos.append(time.perf_counter() - t0)
        top1 += orden[0][0] == esperado
        if esperado is not None:
            con_tool += 1
            rec3 += esperado in [t for t, _ in orden]
        puntajes.append((orden[0][1], orden[0][0] == esperado))
    return top1, rec3, con_tool, puntajes, sorted(tiempos)[len(tiempos) // 2] * 1000


def main():
    from llm import router
    tools, few_shot = preparar()
    lista = casos()
    base = router.ejemplos_base(tools, few_shot, router.atajos_del_registro())
    turnos = [t for f in sorted(glob.glob(str(RAIZ / "logs" / "bmo-*.log")))
              for t in router.turnos_de_log(open(f, errors="ignore"))]
    evaluados = {router.normalizar(t) for t, _, _ in lista}
    aprendidos = [(t, tool) for t, tool in router.ejemplos_aprendidos(turnos)
                  if router.normalizar(t) not in evaluados]

    n = len(lista)
    print("# Router de tools sin entrenamiento (kNN de n-gramas)\n")
    print(f"{n} casos ({sum(o == 'benchmark_tools' for *_, o in lista)} de benchmark_tools, "
          f"{sum(o == 'logs' for *_, o in lista)} frases reales de los logs etiquetadas a mano), "
          f"{sum(e is None for _, e, _ in lista)} sin tool. {len(tools)} tools.\n")
    print("| ejemplos | cuántos | top-1 | recall@3 (con tool) | ms por frase |")
    print("|---|---|---|---|---|")
    resultados = {}
    for nombre, ej in (("base", base), ("base+logs", base + aprendidos)):
        r = router.Router(ej)
        top1, rec3, con_tool, puntajes, ms = evaluar(r, lista)
        resultados[nombre] = puntajes
        print(f"| {nombre} | {len(ej)} | {top1}/{n} ({top1 / n:.0%}) | {rec3}/{con_tool} ({rec3 / con_tool:.0%}) | {ms:.2f} |")
    print("\nAtajo aprendido (con base+logs): ejecutar sin LLM si el mejor parecido pasa el umbral.\n")
    print("| umbral | casos cubiertos | aciertos entre ellos |")
    print("|---|---|---|")
    for umbral in (0.5, 0.6, 0.7, 0.8, 0.9):
        cubiertos = [ok for s, ok in resultados["base+logs"] if s >= umbral]
        if cubiertos:
            print(f"| {umbral} | {len(cubiertos)}/{n} | {sum(cubiertos)}/{len(cubiertos)} ({sum(cubiertos) / len(cubiertos):.0%}) |")


if __name__ == "__main__":
    main()
