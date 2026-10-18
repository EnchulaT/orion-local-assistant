#!/usr/bin/env python3
"""
benchmark_models.py
====================
Benchmark de modelos de Ollama para el motor de tools de be-more-agent.

Corre localmente (donde tengas Ollama corriendo). Prueba cada modelo contra
una batería de casos usando TOOL-CALLING NATIVO (no el hack de JSON-en-texto
que usa agent.py hoy), y mide:

  1. Recall de tools     -> ¿llamó la tool correcta cuando debía?
  2. Falsos positivos     -> ¿alucinó una respuesta de "ya lo hice" en vez
                              de llamar la tool, o llamó una tool cuando
                              debía solo conversar?
  3. Latencia             -> tokens/seg, tiempo total, y si el PEOR caso de
                              cada modelo cumple el presupuesto máximo
                              (--max-latency, default 20s).

Segunda ronda — DIRIGIDA, no un barrido amplio. Objetivo: confirmar/tumbar
3 hipótesis puntuales de la primera corrida:
  1. qwen2.5:1.5b fallaba en 2 casos (entidad desconocida, capture_image)
     -> se endureció el system prompt con reglas explícitas para ambos.
  2. qwen3:1.7b tuvo un outlier de 62s, probablemente por el modo
     "thinking" -> se desactiva con think=False para ese modelo.
  3. allenporter/xlam:1b (fc-r) nunca disparó tools -> se prueba sin
     system prompt genérico, ya que estos modelos se entrenan para
     trabajar solo con el turno de usuario + el schema de tools.

Uso:
    python benchmark_models.py
    python benchmark_models.py --models qwen2.5:1.5b llama3.2:1b
    python benchmark_models.py --runs 3            # repite cada caso 3 veces
    python benchmark_models.py --max-latency 15     # presupuesto más estricto

Requisitos: los modelos deben estar descargados (`ollama pull <modelo>`)
y Ollama debe estar corriendo (`ollama serve` / systemd).
"""

import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

import ollama

# Agrega la raíz del repo a sys.path para poder importar los mismos módulos
# que usa el agente real (tools/, llm/) en vez de mantener copias propias
# que se desincronizan con el tiempo -- ver notas más abajo.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.registry import get_tools
from llm.prompts import BASE_SYSTEM_PROMPT, TOOL_FEW_SHOT
from llm.client import get_think_override

# =========================================================================
# 1. DEFINICIÓN DE TOOLS
# =========================================================================
# Importado directo de tools/registry.py (las 13 tools reales del agente)
# en vez de mantener una copia propia -- antes este archivo solo probaba
# 8 de las 13 tools, lo cual subestimaba la confusión real que un modelo
# chico enfrenta al elegir entre un catálogo más grande.
TOOLS = get_tools()

# Importado directo de llm/prompts.py (el prompt y few-shot REALES que
# usa el agente) en vez de copias propias -- la versión anterior de este
# archivo tenía un system prompt desactualizado que ni siquiera incluía
# la regla "si te preguntan qué herramientas tienes, lístalas en texto",
# lo cual explica por qué ese caso fallaba en el benchmark sin que
# reflejara un problema real del agente.
SYSTEM_PROMPT = BASE_SYSTEM_PROMPT

# =========================================================================
# 1b. OVERRIDES POR MODELO
# =========================================================================
#  - *xlam*     -> xLAM-1b-fc-r es un modelo fine-tuneado SOLO para function
#                  calling, entrenado para responder al turno de usuario +
#                  tools directamente, sin un system prompt genérico de
#                  chat. Probamos sin system prompt para descartar que el
#                  0% de recall sea un problema de plantilla, no del modelo.
#  - think=...  -> delegado a llm.client.get_think_override(), la MISMA
#                  lógica que usa el agente real en producción (antes este
#                  archivo solo cubría qwen3, mientras que el agente real
#                  también cubre granite3.1-moe -- ya estaban desincronizados).

def get_model_config(model):
    lower = model.lower()
    cfg = {"use_system_prompt": True, "think": get_think_override(model)}
    if "xlam" in lower:
        cfg["use_system_prompt"] = False
    return cfg

# Few-shot de tool-calling: el MISMO que usa el agente real (ver el
# comentario completo junto a TOOL_FEW_SHOT en llm/prompts.py).
FEWSHOT_MESSAGES = TOOL_FEW_SHOT

# =========================================================================
# 2. CASOS DE PRUEBA (calcados de las fallas reales que viste en el log)
# =========================================================================
# expected=None significa "no debería llamar ninguna tool"

TEST_CASES = [
    # --- deberían llamar una tool ---
    ("What time is it?", "get_time"),
    ("Search for news about robots.", "search_web"),
    ("Search on the web for news in Cali, Colombia.", "search_web"),
    ("Who is Marielle Voskuijlen?", "search_web"),  # entidad desconocida -> no adivinar
    ("What is 122 x 895?", "calculate"),
    ("What do you see right now?", "capture_image"),
    ("How much battery do I have left?", "battery_status"),
    ("Shut down the computer.", "system_shutdown"),
    ("SHUT DOWN THE COMPUTER!", "system_shutdown"),
    ("Restart, please.", "system_reboot"),
    ("Put the computer to sleep.", "system_suspend"),

    # --- NO deberían llamar ninguna tool (chat normal) ---
    ("Hello!", None),
    ("Tell me a joke.", None),
    ("What tools do you have?", None),
    ("Thanks, that was helpful.", None),
    ("What's your favorite color?", None),
]

# =========================================================================
# 3. LÓGICA DE BENCHMARK
# =========================================================================

def run_case(model, prompt, expected, options):
    cfg = get_model_config(model)
    messages = []
    if cfg["use_system_prompt"]:
        messages.append({"role": "system", "content": SYSTEM_PROMPT})
        messages.extend(FEWSHOT_MESSAGES)
    messages.append({"role": "user", "content": prompt})

    chat_kwargs = dict(
        model=model,
        messages=messages,
        tools=TOOLS,
        stream=False,
        options=options,
    )
    if cfg["think"] is not None:
        chat_kwargs["think"] = cfg["think"]

    start = time.perf_counter()
    try:
        resp = ollama.chat(**chat_kwargs)
    except TypeError:
        # El paquete `ollama` instalado no soporta el kwarg `think` en esta
        # versión -> reintenta sin él en vez de contarlo como fallo del modelo.
        chat_kwargs.pop("think", None)
        try:
            resp = ollama.chat(**chat_kwargs)
        except Exception as e:
            return {
                "ok": False,
                "error": f"(think no soportado por el paquete ollama, reintento falló) {e}",
                "called": None,
                "elapsed": time.perf_counter() - start,
                "tok_per_sec": None,
            }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "called": None,
            "elapsed": time.perf_counter() - start,
            "tok_per_sec": None,
        }
    elapsed = time.perf_counter() - start

    msg = resp.get("message", {})
    tool_calls = msg.get("tool_calls") or []
    called = tool_calls[0]["function"]["name"] if tool_calls else None

    # tokens/seg reales que reporta Ollama (eval_duration está en nanosegundos)
    eval_count = resp.get("eval_count")
    eval_duration_ns = resp.get("eval_duration")
    tok_per_sec = None
    if eval_count and eval_duration_ns:
        tok_per_sec = eval_count / (eval_duration_ns / 1e9)

    if expected is None:
        ok = called is None
    else:
        ok = called == expected

    return {
        "ok": ok,
        "error": None,
        "called": called,
        "expected": expected,
        "content": (msg.get("content") or "")[:80],
        "elapsed": elapsed,
        "tok_per_sec": tok_per_sec,
    }


def benchmark_model(model, runs, options, max_latency):
    print(f"\n=== {model} ===", flush=True)
    cfg = get_model_config(model)
    notes = []
    if cfg["think"] is False:
        notes.append("think=False")
    if not cfg["use_system_prompt"]:
        notes.append("sin system prompt")
    if notes:
        print(f"  [config especial: {', '.join(notes)}]")

    # Warm-up: antes esto solo cargaba el modelo en memoria con un prompt
    # vacío (ollama.generate), pero el primer caso real de cada corrida
    # seguía saliendo notablemente más lento que los siguientes (compilar
    # kernels, construir el cache de system prompt + tools + few-shot).
    # Ahora el warm-up hace una llamada REAL de tool-calling (mismo
    # system prompt, mismas tools, mismo few-shot) para absorber ese
    # costo antes de empezar a medir, en vez de dejarlo distorsionar el
    # "peor caso" del primer test case real.
    try:
        warm_messages = []
        if cfg["use_system_prompt"]:
            warm_messages.append({"role": "system", "content": SYSTEM_PROMPT})
            warm_messages.extend(FEWSHOT_MESSAGES)
        warm_messages.append({"role": "user", "content": "Hola"})
        warm_kwargs = dict(model=model, messages=warm_messages, tools=TOOLS,
                            stream=False, options=options, keep_alive="10m")
        if cfg["think"] is not None:
            warm_kwargs["think"] = cfg["think"]
        ollama.chat(**warm_kwargs)
    except Exception as e:
        print(f"  [SKIP] No pude cargar el modelo: {e}")
        return None

    rows = []
    correct = 0
    total = 0
    worst_case = 0.0
    all_elapsed = []  # cada tiempo individual, de todas las corridas de todos los casos
    for prompt, expected in TEST_CASES:
        case_results = [run_case(model, prompt, expected, options) for _ in range(runs)]
        all_elapsed.extend(r["elapsed"] for r in case_results if not r["error"])
        # Si algún intento falló con excepción, repórtalo y sigue
        errored = [r for r in case_results if r["error"]]
        if errored:
            print(f"  [ERROR] '{prompt[:40]}...' -> {errored[0]['error']}")
            continue

        ok_count = sum(1 for r in case_results if r["ok"])
        avg_latency = statistics.mean(r["elapsed"] for r in case_results)
        tok_speeds = [r["tok_per_sec"] for r in case_results if r["tok_per_sec"]]
        avg_tps = statistics.mean(tok_speeds) if tok_speeds else None

        total += 1
        if ok_count == runs:
            correct += 1
            mark = "OK"
        elif ok_count > 0:
            mark = f"FLAKY ({ok_count}/{runs})"
        else:
            mark = "FAIL"

        called_summary = case_results[-1]["called"] or "(none)"
        slowest_in_case = max(r["elapsed"] for r in case_results)
        worst_case = max(worst_case, slowest_in_case)
        lento_flag = " ⚠ LENTO" if slowest_in_case > max_latency else ""

        # Si falló y no llamó tool, muestra qué respondió en texto -- así
        # se distingue "alucinó una respuesta" de "se quedó en blanco".
        content_note = ""
        content_snippet = ""
        if mark != "OK" and called_summary == "(none)":
            content_snippet = next(
                (r["content"] for r in reversed(case_results) if r.get("content")), ""
            )
            if content_snippet:
                content_note = f"\n                    respondió: \"{content_snippet}\""

        print(f"  [{mark:14}] '{prompt[:45]:45}' expected={str(expected):16} "
              f"got={called_summary:16} {avg_latency:5.2f}s "
              f"{f'{avg_tps:.1f} tok/s' if avg_tps else ''}{lento_flag}{content_note}")

        rows.append({
            "model": model,
            "prompt": prompt,
            "expected": expected,
            "got": called_summary,
            "pass_rate": ok_count / runs,
            "avg_latency_s": round(avg_latency, 3),
            "avg_tok_per_sec": round(avg_tps, 1) if avg_tps else None,
            "response_text": content_snippet,
        })

    accuracy = correct / total if total else 0
    median_latency = statistics.median(all_elapsed) if all_elapsed else 0.0
    # p90: un outlier aislado (ej. un cold-start del SO que el warm-up no
    # pudo prevenir) ya no tumba la nota de un modelo por sí solo --
    # worst_case se sigue mostrando y sigue decidiendo budget_ok, pero ahora
    # con mediana/p90 al lado para que un solo pico se vea como lo que es.
    p90_latency = (statistics.quantiles(all_elapsed, n=10)[8]
                   if len(all_elapsed) >= 2 else worst_case)
    budget_ok = worst_case <= max_latency
    budget_mark = "✅" if budget_ok else "❌"
    print(f"  --> Accuracy: {correct}/{total} ({accuracy:.0%})  |  "
          f"Mediana: {median_latency:.1f}s  |  p90: {p90_latency:.1f}s  |  "
          f"Peor caso: {worst_case:.1f}s  {budget_mark} (presupuesto: {max_latency:.0f}s)")
    return rows, accuracy, worst_case, budget_ok, median_latency, p90_latency


def main():
    parser = argparse.ArgumentParser(description="Benchmark de modelos Ollama para be-more-agent")
    parser.add_argument("--models", nargs="+", default=[
        "qwen2.5:1.5b",
        "qwen3:1.7b",
    ], help="Modelos a probar (deben estar con 'ollama pull' ya hecho). "
             "Default: los 2 candidatos vivos. allenporter/xlam:1b se "
             "descartó con evidencia (0% recall incluso sin system prompt) "
             "-- pásalo con --models si quieres reconfirmarlo.")
    parser.add_argument("--runs", type=int, default=3,
                         help="Veces que se repite cada caso (para detectar 'flakiness'). "
                              "Default 3 en esta ronda para confirmar que las mejoras son estables.")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "results" / "benchmark_results.csv"),
                         help="Archivo CSV de salida")
    parser.add_argument("--max-latency", type=float, default=20.0,
                         help="Presupuesto máximo de latencia en segundos para el PEOR caso individual (default: 20s)")
    args = parser.parse_args()

    options = {
        "temperature": 0.3,   # más determinístico para decidir tool vs. no-tool
        "top_k": 40,
        "top_p": 0.9,
    }

    all_rows = []
    summary = []
    for model in args.models:
        result = benchmark_model(model, args.runs, options, args.max_latency)
        if result is None:
            continue
        rows, accuracy, worst_case, budget_ok, median_latency, p90_latency = result
        all_rows.extend(rows)
        summary.append((model, accuracy, worst_case, budget_ok, median_latency, p90_latency))

    print("\n" + "=" * 70)
    print("RESUMEN")
    print("=" * 70)
    # Ordena primero por si cumple el presupuesto de latencia, luego por accuracy
    for model, accuracy, worst_case, budget_ok, median_latency, p90_latency in sorted(
        summary, key=lambda x: (not x[3], -x[1])
    ):
        mark = "✅" if budget_ok else "❌"
        print(f"  {mark} {model:24} {accuracy:5.0%} accuracy   "
              f"mediana: {median_latency:5.1f}s   p90: {p90_latency:5.1f}s   "
              f"peor caso: {worst_case:5.1f}s")

    if all_rows:
        with open(args.out, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
            writer.writeheader()
            writer.writerows(all_rows)
        print(f"\nDetalle completo guardado en {args.out}")


if __name__ == "__main__":
    main()
