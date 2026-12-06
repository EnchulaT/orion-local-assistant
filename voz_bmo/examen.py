#!/usr/bin/env python3
"""Examen automático de voces Piper: ¿se entiende (WER con whisper) y se parece a BMO (WeSpeaker)?

Sintetiza las frases fijas de `voz_bmo/examen_frases.txt` con cada `.onnx`, las transcribe y mide
el parecido con la huella media de BMO (`models/tts/centroide_bmo.npy`). Ordena las voces por
`puntaje = parecido - 0,5 × WER` (WER sin las frases de 1–2 palabras, que se miden aparte).

    ./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida/voces/ --length-scale 1.15
    ./venv/bin/python voz_bmo/examen.py piper/bmo-es.onnx --salida informe.md

Muestras en models/voces_prueba/examen_<fecha>/<voz>/NN.wav. Whisper usa el puerto 8181 para no
chocar con un BMO abierto (8178) ni con preparar.py (8179).
"""
import argparse
import contextlib
import io
import sys
import time
import wave
from datetime import date
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.examen_metricas import es_frase_corta, puntaje, wer_examen  # noqa: E402

FRASES = RAIZ / "voz_bmo" / "examen_frases.txt"
CENTROIDE = RAIZ / "models" / "tts" / "centroide_bmo.npy"
MUESTRAS = RAIZ / "models" / "voces_prueba"
PUERTO_WHISPER = 8181


def leer_frases(ruta=FRASES):
    return [f.strip() for f in Path(ruta).read_text(encoding="utf-8").splitlines() if f.strip()]


def duracion_wav(ruta):
    with contextlib.closing(wave.open(str(ruta))) as w:
        return w.getnframes() / w.getframerate()


class Juez:
    """Whisper (arrancado una sola vez) + huella de voz: mide un .wav contra el texto que debía decir."""

    def __init__(self, puerto=PUERTO_WHISPER):
        from audio.stt_whisper import WhisperSTT
        from core.config import load_config
        from voz_bmo.extraer_bmo import Huella
        self.stt = WhisperSTT(dict(load_config(), whisper_server_port=puerto,
                                   stt_initial_prompt="Bimo, Cali."))
        with contextlib.redirect_stdout(io.StringIO()):
            self.stt.start_server()
        self.huella = Huella()
        self.centroide = np.load(CENTROIDE)

    def transcribir(self, ruta):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.stt.transcribe(str(ruta)) or ""

    def parecido(self, ruta):
        from voz_bmo.preparar import SR_VAD, leer_audio
        return float(self.huella(leer_audio(Path(ruta), SR_VAD)) @ self.centroide)

    def medir(self, ruta, texto):
        """(wer, parecido, transcripción) de un .wav que debía decir `texto`."""
        t = self.transcribir(ruta)
        return wer_examen(texto, t), self.parecido(ruta), t

    def cerrar(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.stt.stop_server()


def resumir(voz, filas, rtf):
    """filas: [(frase, wer, parecido, transcripción)] → dict con las métricas de una voz."""
    largas = [f for f in filas if not es_frase_corta(f[0])]
    cortas = [f for f in filas if es_frase_corta(f[0])]
    wer = float(np.mean([f[1] for f in largas])) if largas else 0.0
    parecido = float(np.mean([f[2] for f in filas])) if filas else 0.0
    return {"voz": voz, "wer": wer,
            "wer_cortas": float(np.mean([f[1] for f in cortas])) if cortas else 0.0,
            "parecido": parecido, "puntaje": puntaje(wer, parecido), "rtf": rtf,
            "peores": sorted(largas, key=lambda f: -f[1])[:5]}


def examinar_carpeta_wav(carpeta, frases, juez, voz=None):
    """Examina muestras ya sintetizadas: carpeta con NN.wav (NN = línea de la frase, desde 01)."""
    filas = []
    for i, texto in enumerate(frases, start=1):
        ruta = Path(carpeta) / f"{i:02d}.wav"
        if ruta.exists():
            filas.append((texto, *juez.medir(ruta, texto)))
    return resumir(voz or Path(carpeta).name, filas, rtf=float("nan"))


def examinar(onnx, frases, length_scale=1.0, juez=None, carpeta=None):
    """Sintetiza `frases` con la voz `onnx` y la mide. Devuelve voz, wer, wer_cortas, parecido, puntaje, rtf, peores."""
    from piper import PiperVoice, SynthesisConfig
    onnx = Path(onnx)
    propio = juez is None
    juez = juez or Juez()
    carpeta = Path(carpeta or MUESTRAS / f"examen_{date.today()}" / onnx.stem)
    carpeta.mkdir(parents=True, exist_ok=True)
    voz = PiperVoice.load(str(onnx))
    cfg = SynthesisConfig(length_scale=length_scale)
    filas, t_sintesis, t_audio = [], 0.0, 0.0
    try:
        for i, texto in enumerate(frases, start=1):
            ruta = carpeta / f"{i:02d}.wav"
            t0 = time.perf_counter()
            with wave.open(str(ruta), "wb") as w:
                voz.synthesize_wav(texto, w, syn_config=cfg)
            t_sintesis += time.perf_counter() - t0
            t_audio += duracion_wav(ruta)
            filas.append((texto, *juez.medir(ruta, texto)))
    finally:
        if propio:
            juez.cerrar()
    return resumir(onnx.stem, filas, rtf=t_sintesis / max(t_audio, 1e-6))


def voces_de(rutas):
    """Los .onnx de las rutas dadas (archivos o carpetas); salta los que no tienen su .onnx.json."""
    for r in map(Path, rutas):
        for onnx in (sorted(r.glob("*.onnx")) if r.is_dir() else [r]):
            if Path(f"{onnx}.json").exists():
                yield onnx
            else:
                print(f"[AVISO] {onnx.name}: falta {onnx.name}.json, la salto", file=sys.stderr)


def informe(resultados, length_scale):
    res = sorted(resultados, key=lambda r: -r["puntaje"])
    lineas = [f"# Examen de voces ({date.today()}, length_scale {length_scale})", "",
              "Puntaje = parecido − 0,5 × WER (WER sin frases de 1–2 palabras). Más alto = mejor.", "",
              "| Voz | WER | WER cortas | Parecido | Puntaje | RTF |", "|---|---|---|---|---|---|"]
    for r in res:
        lineas.append(f"| {r['voz']} | {r['wer']:.3f} | {r['wer_cortas']:.3f} | {r['parecido']:.3f} "
                      f"| {r['puntaje']:.3f} | {r['rtf']:.2f} |")
    if res:
        lineas += ["", f"## Frases con más error de la mejor ({res[0]['voz']})", ""]
        lineas += [f"- WER {w:.2f}: «{t}» → «{tr}»" for t, w, _p, tr in res[0]["peores"]]
    return "\n".join(lineas) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Examen automático de voces Piper (WER + parecido a BMO).")
    ap.add_argument("voces", nargs="+", help=".onnx o carpetas con .onnx")
    ap.add_argument("--frases", default=str(FRASES))
    ap.add_argument("--length-scale", type=float, default=1.0)
    ap.add_argument("--salida", help="escribe el informe Markdown aquí además de imprimirlo")
    args = ap.parse_args()
    voces = list(voces_de(args.voces))
    if not voces:
        sys.exit("No hay voces que examinar.")
    frases = leer_frases(args.frases)
    juez = Juez()
    resultados = []
    try:
        for onnx in voces:
            r = examinar(onnx, frases, args.length_scale, juez)
            print(f"{r['voz']}: WER {r['wer']:.3f}, parecido {r['parecido']:.3f}, puntaje {r['puntaje']:.3f}",
                  flush=True)
            resultados.append(r)
    finally:
        juez.cerrar()
    texto = informe(resultados, args.length_scale)
    print("\n" + texto)
    if args.salida:
        Path(args.salida).write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    main()
