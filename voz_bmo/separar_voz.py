#!/usr/bin/env python3
"""Paso 0 (opcional): quita la música y los efectos del audio de BMO, dejando solo la voz.

Usa audio-separator con el modelo MelBand RoFormer (Kim), el mejor puntuado para voz. Esos modelos
se entrenaron para separar canto de música: limpian bien la música; algunos efectos de sonido
pueden colarse, y esas frases se descartan en la revisión.

Necesita PyTorch, que BMO no usa: corre en su propio entorno (`voz_bmo/.venv-separar`, fuera de git).
Crearlo una vez:
    uv venv voz_bmo/.venv-separar --python 3.12
    uv pip install --python voz_bmo/.venv-separar/bin/python "audio-separator[cpu]" audioread \\
        --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match

Uso (con ESE python):
    voz_bmo/.venv-separar/bin/python voz_bmo/separar_voz.py
    voz_bmo/.venv-separar/bin/python voz_bmo/separar_voz.py --entrada voz_bmo/episodios \
        --salida voz_bmo/datos/episodios_limpio --solo "Temporada 5 - 17"

Entrada: `voz_bmo/datos/crudo/`. Salida: `voz_bmo/datos/limpio/<nombre>.wav` (solo la voz), que es
lo que lee `preparar.py` si existe. Un archivo ya separado no se vuelve a procesar.
"""
import argparse
import shutil
import sys
import time
from pathlib import Path

DATOS = Path(__file__).resolve().parent / "datos"
CRUDO = DATOS / "crudo"
LIMPIO = DATOS / "limpio"
MODELOS = DATOS / "modelos_separacion"
MODELO = "vocals_mel_band_roformer.ckpt"
EXTENSIONES = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm", ".mp4", ".mkv"}


def main():
    ap = argparse.ArgumentParser(description="Quita música y efectos, deja solo la voz.")
    ap.add_argument("--entrada", default=str(CRUDO), help="carpeta con el audio original")
    ap.add_argument("--salida", default=str(LIMPIO), help="carpeta para la voz separada")
    ap.add_argument("--solo", help="procesar solo los archivos cuyo nombre contenga este texto")
    args = ap.parse_args()
    entrada, salida = Path(args.entrada), Path(args.salida)

    from audio_separator.separator import Separator

    archivos = sorted(p for p in entrada.glob("*") if p.suffix.lower() in EXTENSIONES
                      and (not args.solo or args.solo in p.name))
    pendientes = [p for p in archivos if not (salida / f"{p.stem}.wav").exists()]
    if not pendientes:
        print(f"Nada que separar ({len(archivos)} archivos en {entrada}, todos ya en {salida}).")
        return
    salida.mkdir(parents=True, exist_ok=True)
    temporal = DATOS / "_separando"
    temporal.mkdir(exist_ok=True)

    separador = Separator(output_dir=str(temporal), model_file_dir=str(MODELOS),
                          output_format="WAV", output_single_stem="Vocals")
    separador.load_model(model_filename=MODELO)
    for archivo in pendientes:
        t0 = time.perf_counter()
        salidas = separador.separate(str(archivo))
        voz = next((temporal / Path(s).name for s in salidas if "vocals" in Path(s).name.lower()), None)
        if voz is None or not voz.exists():
            print(f"[ERROR] {archivo.name}: no salió la pista de voz ({salidas})", file=sys.stderr)
            continue
        shutil.move(str(voz), salida / f"{archivo.stem}.wav")
        print(f"[OK] {archivo.name} -> {salida.name}/{archivo.stem}.wav ({time.perf_counter() - t0:.0f} s)", flush=True)
    shutil.rmtree(temporal, ignore_errors=True)
    print("Siguiente: ./venv/bin/python voz_bmo/preparar.py")


if __name__ == "__main__":
    main()
