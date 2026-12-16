#!/usr/bin/env python3
"""Revisa a mano los turnos guardados (core/corpus_turnos.py) y anota el texto correcto.

Por cada turno pendiente reproduce el WAV y muestra lo que se oyó:
  Enter  = está bien (correcto = lo oído)
  texto  = esa es la frase correcta (correcto = lo que escribiste)
  x      = descartar (ruido, nadie habló, otra persona)
  +      = repetir el audio
  q      = salir guardando

    ./venv/bin/python benchmarks/revisar_turnos.py [--carpeta benchmarks/turnos]
"""
import argparse
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))


def leer_turnos(jsonl):
    ruta = Path(jsonl)
    if not ruta.exists():
        return []
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]


def pendientes(turnos):
    """Turnos sin revisar: ni corregidos ni descartados."""
    return [t for t in turnos if "correcto" not in t and not t.get("descartar")]


def marcar(turno, respuesta):
    """Copia del turno con la revisión: "" = lo oído está bien, "x" = descartar, otro = la frase correcta."""
    nuevo = dict(turno)
    if respuesta == "x":
        nuevo["descartar"] = True
    elif respuesta == "":
        nuevo["correcto"] = turno.get("texto", "")
    else:
        nuevo["correcto"] = respuesta
    return nuevo


def escribir_turnos(jsonl, turnos):
    """Reescribe el archivo de forma atómica (tmp + os.replace): un corte no deja el corpus a medias."""
    ruta = Path(jsonl)
    tmp = ruta.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in turnos), encoding="utf-8")
    os.replace(tmp, ruta)


def main():
    ap = argparse.ArgumentParser(description="Revisa y corrige tus turnos guardados.")
    ap.add_argument("--carpeta", default=str(RAIZ / "benchmarks/turnos"))
    args = ap.parse_args()
    import audio  # noqa: F401,E402  (antes que sounddevice: sin cliente JACK)
    import sounddevice as sd
    from audio.hablante import leer_wav

    jsonl = Path(args.carpeta) / "turnos.jsonl"
    turnos = leer_turnos(jsonl)
    cola = pendientes(turnos)
    print(f"{len(cola)} turnos por revisar de {len(turnos)}.")
    for t in cola:
        wav = Path(args.carpeta) / t["archivo"]
        muestras, sr = leer_wav(wav)
        while True:
            sd.play(muestras, sr, blocking=True)
            print(f"\n{t['archivo']}  (motor {t.get('motor', '?')})\n  oído: «{t.get('texto', '')}»")
            r = input("  [Enter] bien · texto = corrección · x = descartar · + = repetir · q = salir: ").strip()
            if r == "+":
                continue
            if r == "q":
                escribir_turnos(jsonl, turnos)
                print("Guardado.")
                return
            nuevo = marcar(t, r)
            turnos[turnos.index(t)] = nuevo
            break
        escribir_turnos(jsonl, turnos)
    print("Listo: no quedan turnos por revisar.")


if __name__ == "__main__":
    main()
