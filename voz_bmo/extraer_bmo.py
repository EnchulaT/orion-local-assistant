#!/usr/bin/env python3
"""Saca frases de BMO de episodios completos (voz ya separada de la música con separar_voz.py).

Pasos:
  1. Corta la voz del episodio en frases con Silero (el mismo `segmentar` de preparar.py).
  2. Huella de voz de cada frase (WeSpeaker ResNet34 vía sherpa-onnx) y similitud con la huella de
     BMO: el centroide de las frases que ya aceptaste en revision.json. Las frases de más de 3 s se
     miden también por mitades y cuenta la peor: así cae un tramo donde hablan BMO y otro seguido.
  3. Solo las frases con similitud >= --umbral se transcriben con whisper y se guardan como
     candidatas en clips/, clips16k/ y transcripciones.json (con "similitud" y "fuente": "episodio"),
     para revisarlas a oído con revisar.py y exportarlas con exportar.py como siempre.

Uso:
    voz_bmo/.venv-separar/bin/python voz_bmo/separar_voz.py --entrada voz_bmo/episodios \\
        --salida voz_bmo/datos/episodios_limpio --solo "Temporada 5 - 17"
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "Temporada 5 - 17" --informe   # solo cuenta minutos
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "Temporada 5 - 17"             # guarda candidatas
    ./venv/bin/python voz_bmo/revisar.py --orden similitud

Los episodios y todo lo que sale de ellos son audio con derechos: viven en voz_bmo/episodios/ y
voz_bmo/datos/, ambos fuera de git.
"""
import argparse
import contextlib
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.preparar import (CLIPS, CLIPS16, DATOS, FRAME, FRAME_S, MARGEN_S, PROMPT_WHISPER,  # noqa: E402
                              SR_VAD, SR_VOZ, TRANSCRIPCIONES, guardar_wav, leer_audio, nombre_seguro,
                              segmentar)

EPISODIOS_LIMPIO = DATOS / "episodios_limpio"
REVISION = DATOS / "revision.json"
MODELO_HABLANTE = RAIZ / "models" / "hablante" / "wespeaker_en_voxceleb_resnet34.onnx"
UMBRAL = 0.72          # BMO contra su centroide: p5 0,79; otras voces (micrófono): máx 0,74
MITADES_DESDE_S = 3.0
UMBRALES_INFORME = (0.60, 0.65, 0.70, 0.72, 0.75, 0.80, 0.85)


class Huella:
    """Huella de voz (vector unitario) de un tramo de audio a 16 kHz."""

    def __init__(self, modelo=MODELO_HABLANTE, hilos=4):
        import sherpa_onnx
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(modelo), num_threads=hilos)
        self._ext = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)

    def __call__(self, audio16):
        s = self._ext.create_stream()
        s.accept_waveform(SR_VAD, np.asarray(audio16, np.float32))
        s.input_finished()
        v = np.array(self._ext.compute(s), np.float64)
        return v / (np.linalg.norm(v) or 1.0)


def similitud_frase(audio16, huella, centroide, mitades_desde_s=MITADES_DESDE_S):
    """Similitud de una frase con BMO. Si es larga, la peor entre la frase entera y sus dos mitades."""
    sims = [float(huella(audio16) @ centroide)]
    if len(audio16) >= mitades_desde_s * SR_VAD:
        medio = len(audio16) // 2
        sims += [float(huella(audio16[:medio]) @ centroide), float(huella(audio16[medio:]) @ centroide)]
    return min(sims)


def centroide_bmo(huella):
    """Centroide (unitario) de las frases aceptadas en revision.json que NO salieron de episodios."""
    from voz_bmo.preparar import leer_audio as _leer
    revision = json.loads(REVISION.read_text(encoding="utf-8"))
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    refs = [c for c, r in revision.items() if r["estado"] == "ok" and trans.get(c, {}).get("fuente") != "episodio"]
    if not refs:
        sys.exit("No hay frases aceptadas en revision.json para usar como referencia de BMO.")
    E = np.stack([huella(_leer(CLIPS16 / f"{c}.wav", SR_VAD)) for c in refs])
    c = E.sum(0)
    return c / np.linalg.norm(c), len(refs)


def frases_del_episodio(ruta):
    """[(t0, t1)] en segundos, con el margen de preparar.py, y el audio a 16 kHz."""
    from audio.vad import SileroVAD
    a16 = leer_audio(ruta, SR_VAD)
    vad = SileroVAD(str(RAIZ / "models" / "silero_vad.onnx"))
    probs = [vad.prob(a16[i:i + FRAME]) for i in range(0, len(a16) - FRAME + 1, FRAME)]
    tramos = [(max(0.0, a * FRAME_S - MARGEN_S), min(len(a16) / SR_VAD, b * FRAME_S + MARGEN_S))
              for a, b in segmentar(probs)]
    return tramos, a16


def minutos_por_umbral(puntos, umbrales=UMBRALES_INFORME):
    """{umbral: (frases, minutos)} con similitud >= umbral. `puntos`: [(similitud, duración_s)]."""
    return {u: (sum(1 for s, _ in puntos if s >= u), sum(d for s, d in puntos if s >= u) / 60) for u in umbrales}


def main():
    ap = argparse.ArgumentParser(description="Saca frases de BMO de episodios (voz ya separada).")
    ap.add_argument("--solo", help="procesar solo los episodios cuyo nombre contenga este texto")
    ap.add_argument("--umbral", type=float, default=UMBRAL, help=f"similitud mínima con BMO (por defecto {UMBRAL})")
    ap.add_argument("--informe", action="store_true", help="solo cuenta minutos por umbral; no guarda nada")
    args = ap.parse_args()

    episodios = sorted(p for p in EPISODIOS_LIMPIO.glob("*.wav") if not args.solo or args.solo in p.name)
    if not episodios:
        sys.exit(f"No hay episodios separados en {EPISODIOS_LIMPIO} (corre antes separar_voz.py).")
    huella = Huella()
    centroide, n_refs = centroide_bmo(huella)
    print(f"Huella de BMO: centroide de {n_refs} frases aceptadas.", flush=True)
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8")) if TRANSCRIPCIONES.exists() else {}

    stt = None
    if not args.informe:
        from audio.fast_stt import FastWhisperSTT
        config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
        config["whisper_server_port"] = 8179
        with contextlib.redirect_stdout(sys.stderr):
            stt = FastWhisperSTT(config)
            stt.start_server()
    try:
        for ep in episodios:
            if not args.informe and any(v.get("origen") == ep.name for v in trans.values()):
                print(f"[OK] {ep.name} ya procesado.")
                continue
            tramos, a16 = frases_del_episodio(ep)
            puntos = []
            for t0, t1 in tramos:
                puntos.append((similitud_frase(a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], huella, centroide), t1 - t0))
            print(f"\n[{ep.name}] {len(a16) / SR_VAD / 60:.1f} min de audio, {len(tramos)} frases "
                  f"({sum(d for _, d in puntos) / 60:.1f} min con voz).")
            print("  similitud >= | frases | minutos")
            for u, (n, m) in minutos_por_umbral(puntos).items():
                print(f"     {u:.2f}     | {n:5d} | {m:5.1f}" + ("   <- umbral" if abs(u - args.umbral) < 1e-9 else ""))
            if args.informe:
                continue
            a22 = leer_audio(ep, SR_VOZ)
            CLIPS.mkdir(parents=True, exist_ok=True)
            CLIPS16.mkdir(parents=True, exist_ok=True)
            origen = "ep_" + nombre_seguro(ep.stem)
            guardadas = 0
            for n, ((t0, t1), (sim, dur)) in enumerate(zip(tramos, puntos)):
                if sim < args.umbral:
                    continue
                clip_id = f"{origen}_{n:04d}"
                guardar_wav(CLIPS / f"{clip_id}.wav", a22[int(t0 * SR_VOZ):int(t1 * SR_VOZ)], SR_VOZ)
                ruta16 = CLIPS16 / f"{clip_id}.wav"
                guardar_wav(ruta16, a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], SR_VAD)
                with contextlib.redirect_stdout(sys.stderr):
                    texto = stt.transcribe(str(ruta16), prompt_override=PROMPT_WHISPER) or ""
                trans[clip_id] = {"texto": texto, "duracion": round(dur, 2), "origen": ep.name,
                                  "similitud": round(sim, 3), "fuente": "episodio"}
                guardadas += 1
                print(f"  {clip_id} ({dur:.1f} s, sim {sim:.2f}): {texto}", flush=True)
            TRANSCRIPCIONES.write_text(json.dumps(trans, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  -> {guardadas} candidatas guardadas.")
    finally:
        if stt is not None:
            with contextlib.redirect_stdout(sys.stderr):
                stt.stop_server()
    if not args.informe:
        print("\nSiguiente: ./venv/bin/python voz_bmo/revisar.py --orden similitud")


if __name__ == "__main__":
    main()
