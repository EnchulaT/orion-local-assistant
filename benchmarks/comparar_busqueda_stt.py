#!/usr/bin/env python3
"""C08: búsqueda voraz contra beam de 2 y 4 caminos en Nemotron, sobre la partición de VALIDACIÓN.

Mismo audio, mismos hilos, misma normalización «norm-1» y un calentamiento previo (una toma que no
cuenta) para cada reconocedor. Guarda solo números (las transcripciones son la voz del usuario).

    ./venv/bin/python -m benchmarks.comparar_busqueda_stt --salida benchmarks/results/stt_busqueda
"""
import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from benchmarks.linea_base_stt import resumir  # noqa: E402

MODELO = RAIZ / "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11"
CONFIGURACIONES = {"voraz": ("greedy_search", 1), "beam2": ("modified_beam_search", 2), "beam4": ("modified_beam_search", 4)}


def crear(metodo, caminos, hilos=4):
    import sherpa_onnx
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(MODELO / "tokens.txt"), encoder=str(MODELO / "encoder.int8.onnx"),
        decoder=str(MODELO / "decoder.int8.onnx"), joiner=str(MODELO / "joiner.int8.onnx"),
        num_threads=hilos, decoding_method=metodo, max_active_paths=caminos)


def transcribir(rec, muestras, sr, idioma="es", cola_s=0.8):
    """→ (texto, segundos de decodificación). El audio se entrega entero, como en `NemotronSTT.transcribe`."""
    t0 = time.perf_counter()
    s = rec.create_stream()
    s.set_option("language", idioma)
    s.accept_waveform(sr, muestras)
    s.accept_waveform(sr, np.zeros(int(sr * cola_s), np.float32))
    s.input_finished()
    while rec.is_ready(s):
        rec.decode_stream(s)
    return (rec.get_result(s) or "").strip(), time.perf_counter() - t0


def percentil(valores, p):
    v = sorted(valores)
    return v[min(len(v) - 1, int(round(p * (len(v) - 1))))]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particion", default="validacion", choices=("entrenamiento", "validacion", "evaluacion"))
    ap.add_argument("--salida", type=Path)
    ap.add_argument("--limite", type=int, default=0, help="usar solo las primeras N tomas (para medir latencia sin carga)")
    args = ap.parse_args(argv)
    from audio.stt_nemotron import leer_wav_mono
    from benchmarks import benchmark_stt_corpus as b
    from benchmarks.etiquetar_terminos import TERMINOS_PRIORITARIOS
    from benchmarks.particionar_corpus import actualizar_desde_corpus
    registros, _ = actualizar_desde_corpus()
    elegidas = {r["archivo"] for r in registros if r["particion"] == args.particion}
    filas = [f for f in csv.DictReader(open(b.CORPUS / "corpus.csv", encoding="utf-8")) if f["archivo"] in elegidas]
    if args.limite:
        filas = filas[:args.limite]
    terminos = [t for t, _ in TERMINOS_PRIORITARIOS]
    audios = [leer_wav_mono(b.CORPUS / f["archivo"]) for f in filas]
    informe = {"meta": {"particion": args.particion, "frases": len(filas), "sherpa_onnx": __import__("sherpa_onnx").__version__,
                        "hilos": 4, "fecha": time.strftime("%Y-%m-%d %H:%M"), "normalizacion": "norm-1"}, "busquedas": {}}
    for nombre, (metodo, caminos) in CONFIGURACIONES.items():
        rec = crear(metodo, caminos)
        transcribir(rec, *audios[0])  # calentamiento, no cuenta
        pares, tiempos = [], []
        for f, (m, sr) in zip(filas, audios):
            texto, dt = transcribir(rec, m, sr)
            pares.append((f["texto"], texto))
            tiempos.append(dt)
        res = resumir(pares, terminos)
        res["latencia_media_s"] = round(statistics.mean(tiempos), 3)
        res["latencia_p95_s"] = round(percentil(tiempos, 0.95), 3)
        informe["busquedas"][nombre] = res
        print(f"{nombre}: WER {res['wer_corpus']:.2%}  media {res['latencia_media_s']} s  p95 {res['latencia_p95_s']} s", file=sys.stderr)
    print(json.dumps(informe, ensure_ascii=False, indent=1))
    if args.salida:
        args.salida.with_suffix(".json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
