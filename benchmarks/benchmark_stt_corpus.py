#!/usr/bin/env python3
"""WER y latencia de los motores de STT sobre el corpus de voz del usuario.

Motores: whisper, parakeet, nemotron560, nemotron160 (elegir con --motores; con sufijo de idioma,
p. ej. nemotron560-es, se fija el idioma en vez de detectarlo). Para whisper y
Parakeet la latencia es la transcripción del archivo entero (empiezan cuando acaba el audio). Para
Nemotron, que es streaming, el audio se le da en frames de 512 como el AudioBus y la latencia se
cuenta **desde el fin del audio** (solo `terminar`); aparte se da el cómputo total.

Usa la configuración real del agente (modelo, idioma y prompt de whisper de config.json) y
levanta su PROPIO whisper-server en el puerto 8179, para no chocar con el de un BMO corriendo
(8178). Aun así compiten por CPU/GPU: córrelo con BMO cerrado.

Uso:
    ./venv/bin/python benchmarks/benchmark_stt_corpus.py > benchmarks/results/stt_corpus.md
    ./venv/bin/python benchmarks/benchmark_stt_corpus.py --motores nemotron560,nemotron160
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


NEMOTRON = "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-{}ms-int8-2026-06-11"
MOTORES = ("whisper", "parakeet", "nemotron560", "nemotron160")


class _NemotronStreaming:
    """Adaptador: alimenta por frames y mide solo lo que tarda tras el fin del audio."""

    def __init__(self, model_dir, idioma=None):
        from audio.stt_nemotron import NemotronSTT
        self.stt = NemotronSTT(model_dir, idioma=idioma)
        self.computo = 0.0

    def transcribe(self, ruta):
        from audio.stt_nemotron import leer_wav_mono
        muestras, sr = leer_wav_mono(ruta)
        t0 = time.perf_counter()
        stream = self.stt.iniciar()
        for i in range(0, len(muestras), 512):
            self.stt.alimentar(stream, muestras[i:i + 512], sr)
        t_fin_audio = time.perf_counter()
        texto = self.stt.terminar(stream, sr)
        self.computo = time.perf_counter() - t0
        return texto, time.perf_counter() - t_fin_audio


def crear_motores(nombres, config):
    motores = {}
    for nombre in nombres:
        if nombre == "whisper":
            from audio.fast_stt import FastWhisperSTT
            motores[nombre] = FastWhisperSTT(config)
            motores[nombre].start_server()
        elif nombre == "parakeet":
            from audio.stt_parakeet import ParakeetSTT
            motores[nombre] = ParakeetSTT(config.get("parakeet_dir", "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"))
        elif nombre.startswith("nemotron"):
            # nemotron560 = idioma automático; nemotron560-es = español fijado.
            ms, _, idioma = nombre.removeprefix("nemotron").partition("-")
            motores[nombre] = _NemotronStreaming(NEMOTRON.format(ms), idioma or None)
        else:
            raise SystemExit(f"motor desconocido: {nombre} (opciones: {', '.join(MOTORES)})")
    return motores


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--motores", default=",".join(MOTORES))
    nombres = [m.strip() for m in parser.parse_args().motores.split(",") if m.strip()]

    config = config_agente()
    config["whisper_server_port"] = PUERTO_BENCHMARK

    with open(CORPUS / "corpus.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    resultados = []  # (tipo, motor, wer, latencia, computo)
    with contextlib.redirect_stdout(sys.stderr):
        motores = crear_motores(nombres, config)
    try:
        for fila in filas:
            ruta = str(CORPUS / fila["archivo"])
            for motor, stt in motores.items():
                with contextlib.redirect_stdout(sys.stderr):
                    if isinstance(stt, _NemotronStreaming):
                        texto, dt = stt.transcribe(ruta)
                        computo = stt.computo
                    else:
                        t0 = time.perf_counter()
                        texto = stt.transcribe(ruta) or ""
                        dt = computo = time.perf_counter() - t0
                resultados.append((fila["tipo"], motor, calcular_wer(fila["texto"], texto), dt, computo))
                print(f"{fila['archivo']} [{motor}] {texto!r}", file=sys.stderr, flush=True)
    finally:
        if "whisper" in motores:
            with contextlib.redirect_stdout(sys.stderr):
                motores["whisper"].stop_server()

    print("# STT sobre el corpus\n")
    print(f"Motores: {', '.join(nombres)}. Whisper: `{config.get('stt_model')}` (con el prompt de "
          "config.json). Nemotron: latencia desde el fin del audio (streaming); cómputo = todo el "
          "procesamiento del turno.\n")
    print("| tipo | motor | n | WER medio | latencia media (s) | cómputo medio (s) |")
    print("|---|---|---|---|---|---|")
    tipos = sorted({r[0] for r in resultados}) + ["TOTAL"]
    for tipo in tipos:
        for motor in nombres:
            grupo = [r for r in resultados if r[1] == motor and (tipo == "TOTAL" or r[0] == tipo)]
            if grupo:
                print(f"| {tipo} | {motor} | {len(grupo)} | {statistics.mean(r[2] for r in grupo):.3f} | "
                      f"{statistics.mean(r[3] for r in grupo):.2f} | {statistics.mean(r[4] for r in grupo):.2f} |")


if __name__ == "__main__":
    main()
