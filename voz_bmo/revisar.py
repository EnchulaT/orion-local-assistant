#!/usr/bin/env python3
"""Paso 2: escucha cada frase y decide si entra al entrenamiento (con el texto correcto).

Por cada frase sin revisar: suena, se muestra lo que entendió Whisper y eliges:
    [Enter]  el texto está bien: aceptar
    e        corregir el texto (escribes la frase como BMO la dice)
    d        descartar (no es BMO, se oye mal, hay música o ruido encima...)
    r        volver a escucharla
    q        salir (lo revisado queda guardado; al volver sigue donde quedó)

La calidad de la voz depende sobre todo de esto: el texto debe coincidir EXACTAMENTE con lo que se
oye. Escribe los nombres como suenan («Bimo», no «BMO»). Ojo con las frases repetidas: Whisper a
veces duplica una frase que se dijo una sola vez. Ante la duda, descarta.

Uso:
    ./venv/bin/python voz_bmo/revisar.py           # solo las pendientes
    ./venv/bin/python voz_bmo/revisar.py --todo    # revisar todas otra vez
    ./venv/bin/python voz_bmo/revisar.py --orden similitud   # candidatas de episodios: las más BMO primero
    ./venv/bin/python voz_bmo/revisar.py --solo ep_           # solo las que salieron de episodios
"""
import argparse
import json
import subprocess
from pathlib import Path

DATOS = Path(__file__).resolve().parent / "datos"
TRANSCRIPCIONES = DATOS / "transcripciones.json"
REVISION = DATOS / "revision.json"


def sonar(ruta):
    subprocess.run(["aplay", "-q", str(ruta)], check=False)


def guardar(decididas):
    """Escribe las decisiones de esta sesión sobre el revision.json ACTUAL (otro script puede haberlo
    cambiado mientras oías: no se pisa)."""
    actual = json.loads(REVISION.read_text(encoding="utf-8")) if REVISION.exists() else {}
    actual.update(decididas)
    REVISION.write_text(json.dumps(actual, ensure_ascii=False, indent=1), encoding="utf-8")
    return actual


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--todo", action="store_true", help="volver a revisar también las ya revisadas")
    ap.add_argument("--orden", choices=("nombre", "similitud"), default="nombre",
                    help="similitud = primero las frases de episodios más parecidas a BMO")
    ap.add_argument("--solo", help="solo las frases cuyo nombre empiece así (p. ej. ep_)")
    args = ap.parse_args()

    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    revision = json.loads(REVISION.read_text(encoding="utf-8")) if REVISION.exists() else {}
    pendientes = [c for c in sorted(trans) if (args.todo or c not in revision)
                  and (not args.solo or c.startswith(args.solo))]
    if args.orden == "similitud":
        pendientes.sort(key=lambda c: -trans[c].get("similitud", 1.0))
    print(f"{len(pendientes)} frases por revisar ({len(revision)} ya revisadas).\n")
    decididas = {}

    for n, clip in enumerate(pendientes, 1):
        texto = revision.get(clip, {}).get("texto") or trans[clip]["texto"]
        ruta = DATOS / "clips" / f"{clip}.wav"
        sim = trans[clip].get("similitud")
        print(f"[{n}/{len(pendientes)}] {clip} ({trans[clip]['duracion']} s"
              + (f", parecido a BMO {sim:.2f})" if sim is not None else ")"))
        if n == 1:
            print("   (Escribe los nombres como suenan: «Bimo», no «BMO»; ojo con frases duplicadas.)")
        while True:
            sonar(ruta)
            print(f"   Whisper: {texto}")
            op = input("   [Enter]=bien  e=corregir  d=descartar  r=repetir  q=salir > ").strip().lower()
            if op == "r":
                continue
            if op == "q":
                guardar(decididas)
                print("Guardado. Al volver a correrlo sigue donde quedó.")
                return
            if op == "d":
                revision[clip] = {"estado": "descartado", "texto": texto}  # no es BMO, ruido, música...
            elif op == "e":
                nuevo = input("   Texto correcto: ").strip()
                revision[clip] = {"estado": "ok", "texto": nuevo or texto}
            else:
                revision[clip] = {"estado": "ok", "texto": texto}
            break
        decididas[clip] = revision[clip]
        revision = guardar(decididas)

    aceptadas = [c for c, r in revision.items() if r["estado"] == "ok"]
    minutos = sum(trans[c]["duracion"] for c in aceptadas if c in trans) / 60
    print(f"\nListo: {len(aceptadas)} frases aceptadas, {minutos:.1f} min. "
          f"Siguiente: ./venv/bin/python voz_bmo/exportar.py")


if __name__ == "__main__":
    main()
