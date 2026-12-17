#!/usr/bin/env python3
"""E27: competencia entre transcripción, síntesis, conversación y trabajador.

Cada función corre en su propio hilo repitiendo su operación: primero SOLA (línea base) y luego las cuatro A LA VEZ,
durante `--segundos`. Se mide latencia p50/p95 de cada operación, cuántas se completaron y el pico de RAM conjunto
(este proceso + los llama-server). «Pérdida» = operación que falla o que tarda más del doble del p95 de la corrida sola.
Usa solo frases genéricas y las tomas de benchmarks/corpus (voz del usuario, uso local; no se guarda ninguna transcripción).

Uso (arranca dos llama-server y carga Nemotron y Piper: ocupa ~3 GB y la CPU entera ~2 minutos):
    ./venv/bin/python benchmarks/competencia_recursos.py --salida benchmarks/results/e27_competencia
"""
import argparse
import csv
import json
import statistics
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core.config import load_config  # noqa: E402
from llm import llamacpp  # noqa: E402
from llm.opciones import OLLAMA_OPTIONS_CHAT  # noqa: E402
from llm.prompts import PROMPT_CHARLA  # noqa: E402


def percentil(valores, p):
    if not valores:
        return None
    v = sorted(valores)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def resumir(tiempos, fallos=0, referencia=None):
    """tiempos: segundos de cada operación completada → {n, p50, p95, fallos, perdidas}."""
    lim = 2 * referencia if referencia else None
    perdidas = fallos + (sum(t > lim for t in tiempos) if lim else 0)
    return {"n": len(tiempos), "p50": round(statistics.median(tiempos), 3) if tiempos else None,
            "p95": round(percentil(tiempos, 95), 3) if tiempos else None, "fallos": fallos, "perdidas": perdidas}


def rss_total_gb(pids):
    total = 0
    for pid in pids:
        try:
            for linea in open(f"/proc/{pid}/status"):
                if linea.startswith("VmRSS:"):
                    total += int(linea.split()[1])
        except OSError:
            pass
    return total / 1024 ** 2


def correr(operaciones, segundos, pids):
    """operaciones: {nombre: callable} → ({nombre: ([tiempos], fallos)}, pico_rss_gb)."""
    parar = time.monotonic() + segundos
    datos = {n: ([], [0]) for n in operaciones}
    pico = [0.0]

    def bucle(nombre, f):
        tiempos, fallos = datos[nombre]
        while time.monotonic() < parar:
            t = time.perf_counter()
            try:
                f()
                tiempos.append(time.perf_counter() - t)
            except Exception:
                fallos[0] += 1

    def vigilar():
        while time.monotonic() < parar:
            pico[0] = max(pico[0], rss_total_gb(pids()))
            time.sleep(0.5)

    hilos = [threading.Thread(target=bucle, args=(n, f)) for n, f in operaciones.items()] + [threading.Thread(target=vigilar)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return {n: (t, f[0]) for n, (t, f) in datos.items()}, pico[0]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--segundos", type=int, default=45)
    ap.add_argument("--salida", type=Path)
    args = ap.parse_args(argv)
    import os
    from audio import fast_tts
    from audio.stt_nemotron import NemotronSTT
    cfg = load_config()
    wavs = [str(RAIZ / "benchmarks" / "corpus" / f["archivo"]) for f in csv.DictReader(open(RAIZ / "benchmarks/corpus/corpus.csv", encoding="utf-8"))][:12]
    stt = NemotronSTT(cfg["nemotron_dir"], 4, "es")
    chat = llamacpp.Servidor({**cfg, "llamacpp_modelo": "models/llm/LFM3-1.7B-Q4_K_M.gguf", "llamacpp_puerto": 8340, "llamacpp_hilos": 6,
                              "llamacpp_ctx": 4096, "llamacpp_cache_ram_mb": 0, "llamacpp_ngl": 0})
    obrero = llamacpp.Servidor({**cfg, "llamacpp_modelo": cfg["encargar_modelo"], "llamacpp_puerto": 8345, "llamacpp_ctx": 4096,
                                "llamacpp_hilos": 3, "llamacpp_cache_ram_mb": 0, "llamacpp_ngl": 0, "baja_prioridad": True})
    chat.arrancar()
    obrero.arrancar()
    cuenta = {"i": 0}

    def op_stt():
        cuenta["i"] += 1
        stt.transcribe(wavs[cuenta["i"] % len(wavs)])

    def op_tts():
        cuenta["i"] += 1
        r = fast_tts.sintetizar_frase(None, cfg, f"Esta es la frase número {cuenta['i']} para medir la voz con calma.")
        if r:                                            # la síntesis es perezosa: hay que recorrer el audio
            for _ in r[1]:
                pass

    def pedir(servidor, sistema, pregunta, n):
        for _ in servidor.chat(messages=[{"role": "system", "content": sistema}, {"role": "user", "content": pregunta}], stream=True,
                               options={**OLLAMA_OPTIONS_CHAT, "num_predict": n, "temperature": 0}):
            pass

    ops = {"stt": op_stt, "tts": op_tts,
           "chat": lambda: pedir(chat, PROMPT_CHARLA, "Dame una idea para el domingo.", 40),
           "trabajador": lambda: pedir(obrero, "Eres un asistente breve.", "Enumera tres tareas de mantenimiento de un servidor.", 60)}
    pids = lambda: [os.getpid(), chat.proceso.pid, obrero.proceso.pid]
    try:
        for f in ops.values():                           # calentamiento (carga de modelos y primeras llamadas)
            try:
                f()
            except Exception:
                pass
        sola = {}
        for n, f in ops.items():
            r, _ = correr({n: f}, args.segundos // 3, pids)
            sola[n] = resumir(*[r[n][0], r[n][1]])
            print("sola", n, sola[n], flush=True)
        junto, pico = correr(ops, args.segundos, pids)
    finally:
        chat.detener()
        obrero.detener()
    res = {n: resumir(junto[n][0], junto[n][1], sola[n]["p95"]) for n in ops}
    informe = {"sola": sola, "junto": res, "pico_ram_gb": round(pico, 2), "segundos": args.segundos, "fecha": time.strftime("%Y-%m-%d %H:%M")}
    print(json.dumps(informe, ensure_ascii=False, indent=1))
    if args.salida:
        args.salida.with_suffix(".json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
        md = [f"# E27 — competencia entre STT, TTS, charla y trabajador\n\n{informe['fecha']}. Cada operación en bucle durante {args.segundos} s, sola y las cuatro a la vez; "
              f"pico de RAM conjunta **{informe['pico_ram_gb']} GB**.\n",
              "| función | sola p50 (s) | sola p95 (s) | junto p50 (s) | junto p95 (s) | completadas (junto) | pérdidas |", "|---|---|---|---|---|---|---|"]
        for n in ops:
            s, j = sola[n], res[n]
            md.append(f"| {n} | {s['p50']} | {s['p95']} | {j['p50']} | {j['p95']} | {j['n']} | {j['perdidas']} |")
        args.salida.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
