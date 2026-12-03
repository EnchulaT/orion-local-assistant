#!/usr/bin/env python3
"""WER y latencia de whisper frente a Parakeet sobre el corpus de voz del usuario.

Usa la configuración real del agente (modelo, idioma y prompt de whisper de config.json) y
levanta su PROPIO whisper-server en el puerto 8179, para no chocar con el de un BMO corriendo
(8178). Aun así compiten por CPU/GPU: córrelo con BMO cerrado.

Uso:
    ./venv/bin/python benchmarks/benchmark_stt_corpus.py > benchmarks/results/stt_corpus.md
"""
import contextlib
import csv
import importlib.util
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from benchmarks.metricas import calcular_wer  # noqa: E402

CORPUS = RAIZ / "benchmarks" / "corpus"
PUERTO_BENCHMARK = 8179


def config_agente():
    spec = importlib.util.spec_from_file_location("agent", RAIZ / "agent.py")
    agente = importlib.util.module_from_spec(spec)
    sys.modules["agent"] = agente
    with contextlib.redirect_stdout(sys.stderr):
        spec.loader.exec_module(agente)
    return dict(agente.CURRENT_CONFIG)


def main():
    config = config_agente()
    config["whisper_server_port"] = PUERTO_BENCHMARK

    from audio.fast_stt import FastWhisperSTT
    from audio.stt_parakeet import ParakeetSTT

    with open(CORPUS / "corpus.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    resultados = []  # (tipo, motor, wer, segundos)
    with contextlib.redirect_stdout(sys.stderr):
        whisper = FastWhisperSTT(config)
        whisper.start_server()
        parakeet = ParakeetSTT(config.get("parakeet_dir", "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"))
    try:
        for fila in filas:
            ruta = str(CORPUS / fila["archivo"])
            for motor, stt in (("whisper", whisper), ("parakeet", parakeet)):
                with contextlib.redirect_stdout(sys.stderr):
                    t0 = time.perf_counter()
                    texto = stt.transcribe(ruta) or ""
                    dt = time.perf_counter() - t0
                resultados.append((fila["tipo"], motor, calcular_wer(fila["texto"], texto), dt))
                print(f"{fila['archivo']} [{motor}] {texto!r}", file=sys.stderr, flush=True)
    finally:
        with contextlib.redirect_stdout(sys.stderr):
            whisper.stop_server()

    print("# STT sobre el corpus: whisper frente a Parakeet\n")
    print(f"Whisper: `{config.get('stt_model')}` (con el prompt de config.json). "
          f"Parakeet: `{config.get('parakeet_dir', 'models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8')}`.\n")
    print("| tipo | motor | n | WER medio | latencia media (s) |")
    print("|---|---|---|---|---|")
    tipos = sorted({r[0] for r in resultados}) + ["TOTAL"]
    for tipo in tipos:
        for motor in ("whisper", "parakeet"):
            grupo = [r for r in resultados if r[1] == motor and (tipo == "TOTAL" or r[0] == tipo)]
            if grupo:
                print(f"| {tipo} | {motor} | {len(grupo)} | {statistics.mean(r[2] for r in grupo):.3f} | "
                      f"{statistics.mean(r[3] for r in grupo):.2f} |")


if __name__ == "__main__":
    main()
