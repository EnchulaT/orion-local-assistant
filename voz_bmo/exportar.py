#!/usr/bin/env python3
"""Paso 3: arma el dataset para entrenar la voz en Colab y lo comprime en un zip.

Toma las frases aceptadas en `revision.json` y crea:
- `voz_bmo/datos/dataset/wavs/*.wav` y `voz_bmo/datos/dataset/metadata.csv` (`archivo.wav|texto`,
  el formato de `python3 -m piper.train fit`).
- `voz_bmo/datos/dataset_bmo.zip`: esto es lo que se sube a Google Drive.

Antes revisa que cada texto se pueda convertir a fonemas en español (`es-419`, el mismo idioma de la
voz mexicana desde la que se ajusta).

Uso:
    ./venv/bin/python voz_bmo/exportar.py
    ./venv/bin/python voz_bmo/exportar.py --sin-revision   # usa lo de Whisper tal cual (solo para probar)
    ./venv/bin/python voz_bmo/exportar.py --con-sinteticas # además dataset_bmo_mezcla.zip (reales ×2 + sintéticas)
    ./venv/bin/python voz_bmo/exportar.py --solo-origen AT_  # solo frases de episodios cuyo archivo empiece así
"""
import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

DATOS = Path(__file__).resolve().parent / "datos"
TRANSCRIPCIONES = DATOS / "transcripciones.json"
REVISION = DATOS / "revision.json"
DATASET = DATOS / "dataset"
ZIP = DATOS / "dataset_bmo.zip"
MEZCLA = DATOS / "dataset_mezcla"
ZIP_MEZCLA = DATOS / "dataset_bmo_mezcla.zip"
SINTETICAS = DATOS / "sinteticas"
REPETIR_REALES = 2          # en la mezcla las reales pesan el doble
ESPEAK = "es-419"
MIN_S, MAX_S = 0.8, 15.0


def limpiar_texto(texto):
    """Una línea, sin el separador del CSV y con espacios normales."""
    texto = (texto or "").replace("|", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", texto).strip()


def fonemizador():
    """Función texto -> fonemas en es-419 con la librería de Piper, o None si no está instalada."""
    try:
        from piper.phonemize_espeak import EspeakPhonemizer
    except Exception:
        return None
    fon = EspeakPhonemizer()
    return lambda texto: fon.phonemize(ESPEAK, texto)


def comprimir(carpeta, zip_destino):
    with zipfile.ZipFile(zip_destino, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in sorted(carpeta.rglob("*")):
            if ruta.is_file():
                z.write(ruta, ruta.relative_to(carpeta.parent))


def leer_sinteticas(carpeta=SINTETICAS):
    """[(archivo.wav, texto)] de sinteticas/metadata.csv cuyo wav existe."""
    meta = carpeta / "metadata.csv"
    if not meta.exists():
        return []
    filas = []
    for linea in meta.read_text(encoding="utf-8").splitlines():
        archivo, _, texto = linea.partition("|")
        if texto and (carpeta / "wavs" / archivo).exists():
            filas.append((archivo, limpiar_texto(texto)))
    return filas


def armar_mezcla(filas_reales, sinteticas, destino=MEZCLA, repetir=REPETIR_REALES, origen_sint=None):
    """Carpeta destino/ con wavs/ (reales + sintéticas) y metadata.csv con las reales repetidas."""
    if destino.exists():
        shutil.rmtree(destino)
    (destino / "wavs").mkdir(parents=True)
    lineas = []
    for clip, texto, _ in filas_reales:
        shutil.copy2(DATASET / "wavs" / f"{clip}.wav", destino / "wavs" / f"{clip}.wav")
        lineas += [f"{clip}.wav|{texto}\n"] * repetir
    for archivo, texto in sinteticas:
        shutil.copy2((origen_sint or SINTETICAS) / "wavs" / archivo, destino / "wavs" / archivo)
        lineas.append(f"{archivo}|{texto}\n")
    (destino / "metadata.csv").write_text("".join(lineas), encoding="utf-8")
    return len(lineas)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sin-revision", action="store_true",
                    help="aceptar todas las frases con el texto de Whisper (solo para probar el flujo)")
    ap.add_argument("--con-sinteticas", action="store_true",
                    help=f"además {ZIP_MEZCLA.name}: reales ×{REPETIR_REALES} + {SINTETICAS.name}/metadata.csv")
    ap.add_argument("--sinteticas", type=Path, default=SINTETICAS,
                    help="carpeta del corpus sintético (con metadata.csv y wavs/)")
    ap.add_argument("--solo-origen", help="solo frases cuyo archivo de origen empiece así (p. ej. AT_)")
    args = ap.parse_args()

    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    if args.sin_revision:
        revision = {c: {"estado": "ok", "texto": v["texto"]} for c, v in trans.items()}
    else:
        if not REVISION.exists():
            sys.exit("Primero revisa las frases: ./venv/bin/python voz_bmo/revisar.py")
        revision = json.loads(REVISION.read_text(encoding="utf-8"))

    fonemizar = fonemizador()
    if fonemizar is None:
        print("[AVISO] piper-tts no está instalado: no se comprueban los fonemas.")

    filas, saltadas = [], []
    for clip, r in sorted(revision.items()):
        if r["estado"] != "ok" or clip not in trans:
            continue
        if args.solo_origen and not trans[clip].get("origen", "").startswith(args.solo_origen):
            continue
        texto, dur = limpiar_texto(r["texto"]), trans[clip]["duracion"]
        motivo = None
        if not texto:
            motivo = "sin texto"
        elif not MIN_S <= dur <= MAX_S:
            motivo = f"duración {dur} s fuera de [{MIN_S}, {MAX_S}]"
        elif fonemizar is not None:
            try:
                if not any(fonemizar(texto)):
                    motivo = "sin fonemas"
            except Exception as e:
                motivo = f"no se pudo fonemizar ({e})"
        if motivo:
            saltadas.append((clip, motivo))
        else:
            filas.append((clip, texto, dur))

    if DATASET.exists():
        shutil.rmtree(DATASET)
    (DATASET / "wavs").mkdir(parents=True)
    for clip, _, _ in filas:
        shutil.copy2(DATOS / "clips" / f"{clip}.wav", DATASET / "wavs" / f"{clip}.wav")
    (DATASET / "metadata.csv").write_text(
        "".join(f"{clip}.wav|{texto}\n" for clip, texto, _ in filas), encoding="utf-8")

    comprimir(DATASET, ZIP)

    for clip, motivo in saltadas:
        print(f"[SALTADA] {clip}: {motivo}")
    minutos = sum(d for _, _, d in filas) / 60
    print(f"\nDataset: {len(filas)} frases, {minutos:.1f} min -> {ZIP}")
    if args.con_sinteticas:
        sint = leer_sinteticas(args.sinteticas)
        if not sint:
            print(f"[AVISO] No hay sintéticas en {args.sinteticas}/metadata.csv: no armo la mezcla.")
        else:
            n = armar_mezcla(filas, sint, origen_sint=args.sinteticas)
            comprimir(MEZCLA, ZIP_MEZCLA)
            print(f"Mezcla: {len(filas)} reales ×{REPETIR_REALES} + {len(sint)} sintéticas = {n} líneas -> {ZIP_MEZCLA}")
    if minutos < 10:
        print("Con menos de ~10 min la voz suele salir inestable: sirve como prueba, no como versión final.")
    print("Siguiente: sube el zip a Google Drive (carpeta bmo_voz) y abre voz_bmo/entrenar_colab.ipynb en Colab.")


if __name__ == "__main__":
    main()
