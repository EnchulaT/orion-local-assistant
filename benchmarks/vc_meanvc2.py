#!/usr/bin/env python3
"""Conversión de voz con MeanVC2 sobre una carpeta de NN.wav (prueba «Piper + conversor → BMO»).

Corre con el venv propio de MeanVC2 (PyTorch CPU), no con el de BMO:

    models/vc/venv-meanvc/bin/python benchmarks/vc_meanvc2.py \
        models/voces_prueba/vc_2026-12-06/fuente_claude \
        models/voces_prueba/vc_2026-12-06/claude_meanvc_120 \
        --ref models/tts/ref/ref_real_25s_AT_DL_BMO.wav --modelo 120ms

Carga los modelos una sola vez, convierte cada NN.wav y escribe NN.wav (16 kHz) en la salida.
Imprime el RTF (tiempo de cálculo / duración del audio; < 1 = más rápido que tiempo real),
contando la extracción de rasgos del ASR + el DiT + Vocos, sin la huella del hablante (se calcula
una vez por referencia). Después se mide con voz_bmo/examen.py (examinar_carpeta_wav).

Repo y pesos en models/vc/MeanVC2 (no versionado), ver docs/superpowers/plans/2026-12-06-tts-streaming.md.
"""
import argparse
import json
import os
import sys
import time
import types
from pathlib import Path

import soundfile as sf
import torch

RAIZ = Path(__file__).resolve().parents[1]
MEANVC = RAIZ / "models" / "vc" / "MeanVC2"
sys.path.insert(0, str(MEANVC / "src" / "infer"))
sys.path.insert(0, str(MEANVC))

# src/model/__init__.py importa el Trainer, que arrastra dependencias de entrenamiento (wandb,
# funasr, zhconv...). Para inferir no hace falta: se reemplaza por un módulo vacío.
_trainer = types.ModuleType("src.model.trainer")
_trainer.Trainer = None
sys.modules["src.model.trainer"] = _trainer

from infer_e2e import (MODEL_PRESETS, DiT, extract_bn, extract_spk_emb,  # noqa: E402
                       load_asr_model, load_checkpoint, load_spk_model, vc_inference)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("entrada", help="carpeta con NN.wav")
    ap.add_argument("salida", help="carpeta donde escribir NN.wav convertidos")
    ap.add_argument("--ref", required=True, help="wav de referencia de BMO (timbre de destino)")
    ap.add_argument("--modelo", default="120ms", choices=sorted(MODEL_PRESETS))
    ap.add_argument("--pasos", type=int, default=3)
    ap.add_argument("--hilos", type=int, default=0, help="torch.set_num_threads (0 = por defecto)")
    args = ap.parse_args()

    if args.hilos:
        torch.set_num_threads(args.hilos)
    torch.manual_seed(0)
    p = MODEL_PRESETS[args.modelo]
    asr = load_asr_model(p["asr_ckpt"], "cpu")
    with open(p["vc_config"]) as f:
        cfg = json.load(f)
    vc = load_checkpoint(DiT(**cfg["model"]), p["vc_ckpt"], device="cpu", use_ema=True).float().eval()
    vocos = torch.jit.load(str(MEANVC / "ckpts" / "vocos" / "vocos.pt"))

    spk_model = load_spk_model("cpu")
    spk = extract_spk_emb(args.ref, spk_model, "cpu")
    del spk_model

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    total_calc = total_audio = 0.0
    for wav in sorted(Path(args.entrada).glob("[0-9][0-9].wav")):
        t0 = time.perf_counter()
        bn = extract_bn(str(wav), asr, window=p["bn_window"], stride=p["bn_stride"],
                        offset_init=p["offset_init"], offset_step=p["offset_step"],
                        req_cache=p["req_cache"])
        _, audio = vc_inference(vc, vocos, bn, spk, p["chunk_size"], p["block_size"], args.pasos, "cpu")
        calc = time.perf_counter() - t0
        audio = audio.squeeze().numpy()
        dur = len(audio) / 16000
        total_calc += calc
        total_audio += dur
        sf.write(salida / wav.name, audio, 16000)
        print(f"{wav.name}: {dur:.1f} s de audio en {calc:.2f} s (RTF {calc / dur:.2f})", flush=True)
    print(f"RTF total {total_calc / total_audio:.3f} ({total_audio:.0f} s de audio, "
          f"{os.cpu_count()} CPUs, {torch.get_num_threads()} hilos de torch)")


if __name__ == "__main__":
    main()
