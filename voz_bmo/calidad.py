#!/usr/bin/env python3
"""Filtro de calidad de las frases aprobadas (revision.json, estado "ok") antes de entrenar Piper.

Mide cada frase y marca el 5 % peor del propio dataset en cada medida, para oírlas y decidir:
  - hablante: parecido con la huella media de BMO (WeSpeaker). Bajo = otra voz encima, bostezo,
    efecto... En frases de más de 3 s cuenta la peor mitad.
  - ruido: diferencia entre las partes fuertes y el fondo (p90 - p10 de la energía por tramos de
    20 ms). Poca diferencia = música o ruido que la separación no quitó.
  - volumen: energía de la voz muy distinta del resto.
  - velocidad: letras por segundo según el texto. Muy pocas = silencios o sonidos sin texto;
    muchas = texto que no corresponde o frase cortada.
  - recorte: muestras saturadas.
  - duración: menos de 1 s o más de 12 s.
  - silencio: más de 0,5 s sin voz al principio o al final (no es grave; solo aviso).

Uso:
    ./venv/bin/python voz_bmo/calidad.py           # informe (y voz_bmo/datos/calidad.json)
    ./venv/bin/python voz_bmo/calidad.py --oir     # oír las marcadas, peor primero: Enter=se queda,
                                                   # d=descartar, r=repetir, q=salir
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.extraer_bmo import REVISION, Huella  # noqa: E402
from voz_bmo.preparar import CLIPS, CLIPS16, DATOS, SR_VAD, SR_VOZ, TRANSCRIPCIONES, leer_audio  # noqa: E402

SALIDA = DATOS / "calidad.json"
PEOR_PCT = 5.0         # se marca el 5 % peor de cada medida (en las de dos lados, 2,5 % por punta)
DUR_MIN, DUR_MAX = 1.0, 12.0
SILENCIO_MAX_S = 0.5
TRAMO_S = 0.02


def percentil_rango(x):
    """Posición de cada valor en el dataset, de 0 (el más bajo) a 100 (el más alto)."""
    x = np.asarray(x, float)
    return 100.0 * np.argsort(np.argsort(x)) / max(len(x) - 1, 1)


def energia_db(a, sr):
    n = int(TRAMO_S * sr)
    tramos = a[: len(a) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((tramos ** 2).mean(axis=1)) + 1e-9)


def medir(a22, a16, texto, huella, centroide):
    db = energia_db(a22, SR_VOZ)
    p10, p90 = np.percentile(db, [10, 90])
    voz = db > p90 - 20
    idx = np.flatnonzero(voz)
    sil_ini = idx[0] * TRAMO_S if len(idx) else 0.0
    sil_fin = (len(db) - 1 - idx[-1]) * TRAMO_S if len(idx) else 0.0
    dur = len(a22) / SR_VOZ
    sims = [float(huella(a16) @ centroide)]
    if dur >= 3.0:
        m = len(a16) // 2
        sims += [float(huella(a16[:m]) @ centroide), float(huella(a16[m:]) @ centroide)]
    letras = len(re.sub(r"[^a-záéíóúñü]", "", texto.lower()))
    return {"duracion": round(dur, 2), "hablante": round(min(sims), 3), "ruido_db": round(p90 - p10, 1),
            "volumen_db": round(float(np.median(db[voz])), 1) if voz.any() else -99.0,
            "velocidad": round(letras / max(dur - sil_ini - sil_fin, 0.3), 1),
            "recorte": round(float(np.mean(np.abs(a22) >= 0.99)), 5),
            "silencio": round(max(sil_ini, sil_fin), 2)}


def marcar(m):
    """Añade a cada medida la lista "motivos" (vacía = sin problemas) y un "puntaje" (mayor = peor).
    Marca el PEOR_PCT % de cada medida: las distribuciones no son normales (el ruido de fondo tiene
    dos grupos, micrófono y pistas separadas), así que un z sobre la mediana casi no marcaba nada."""
    claves = list(m)
    rango = {c: percentil_rango([m[k][c] for k in claves])
             for c in ("hablante", "ruido_db", "volumen_db", "velocidad")}
    for i, k in enumerate(claves):
        r, motivos, peor = m[k], [], 0.0
        # solo_bajo: solo es malo quedarse corto (poco parecido a BMO, poca diferencia con el fondo)
        for c, solo_bajo, nombre in (("hablante", True, "otra voz/sonido"), ("ruido_db", True, "ruido de fondo"),
                                     ("volumen_db", False, "volumen raro"), ("velocidad", False, "texto/velocidad rara")):
            p = rango[c][i]
            malo = PEOR_PCT - p if solo_bajo else PEOR_PCT / 2 - min(p, 100 - p)
            if malo > 0:
                motivos.append(f"{nombre} ({c}={r[c]})")
            peor = max(peor, malo)
        if r["recorte"] > 0.001:
            motivos.append(f"saturada ({r['recorte']:.2%})")
        if not DUR_MIN <= r["duracion"] <= DUR_MAX:
            motivos.append(f"duración {r['duracion']} s")
        if r["silencio"] > SILENCIO_MAX_S:
            motivos.append(f"silencio {r['silencio']} s (aviso)")
        r["motivos"], r["puntaje"] = motivos, round(peor + 2 * sum("aviso" not in x for x in motivos), 2)


def oir(m, trans):
    graves = sorted((k for k, r in m.items() if any("aviso" not in x for x in r["motivos"])),
                    key=lambda k: -m[k]["puntaje"])
    print(f"{len(graves)} frases marcadas. Enter=se queda  d=descartar  r=repetir  q=salir\n")
    for n, k in enumerate(graves, 1):
        print(f"[{n}/{len(graves)}] {k} ({m[k]['duracion']} s): {trans[k]['texto']}")
        print("   " + "; ".join(m[k]["motivos"]))
        while True:
            subprocess.run(["aplay", "-q", str(CLIPS / f"{k}.wav")], check=False)
            op = input("   > ").strip().lower()
            if op != "r":
                break
        if op == "q":
            return
        if op == "d":
            rev = json.loads(REVISION.read_text(encoding="utf-8"))   # releer: puede cambiar por fuera
            rev[k] = {**rev[k], "estado": "descartado", "auto": "calidad"}
            REVISION.write_text(json.dumps(rev, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--oir", action="store_true", help="oír las marcadas y decidir (usa calidad.json)")
    args = ap.parse_args()

    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    rev = json.loads(REVISION.read_text(encoding="utf-8"))
    ok = sorted(k for k, r in rev.items() if r["estado"] == "ok" and k in trans)

    if args.oir:
        m = json.loads(SALIDA.read_text(encoding="utf-8"))
        oir({k: v for k, v in m.items() if k in ok}, trans)
        return

    huella = Huella()
    audios = {k: (leer_audio(CLIPS / f"{k}.wav", SR_VOZ), leer_audio(CLIPS16 / f"{k}.wav", SR_VAD)) for k in ok}
    centroide = np.mean([huella(a16) for _, a16 in audios.values()], axis=0)
    centroide /= np.linalg.norm(centroide)
    m = {k: medir(a22, a16, rev[k].get("texto") or trans[k]["texto"], huella, centroide)
         for k, (a22, a16) in audios.items()}
    marcar(m)
    SALIDA.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")

    graves = [k for k in m if any("aviso" not in x for x in m[k]["motivos"])]
    total = sum(r["duracion"] for r in m.values()) / 60
    quitar = sum(m[k]["duracion"] for k in graves) / 60
    for k in sorted(graves, key=lambda k: -m[k]["puntaje"]):
        print(f"{m[k]['puntaje']:5.1f}  {k} ({m[k]['duracion']} s)  " + "; ".join(m[k]["motivos"]))
    avisos = sum(1 for r in m.values() if r["motivos"] and all("aviso" in x for x in r["motivos"]))
    print(f"\n{len(m)} frases, {total:.1f} min. Marcadas: {len(graves)} ({quitar:.1f} min); "
          f"solo con aviso de silencio: {avisos}.")
    print("Siguiente: ./venv/bin/python voz_bmo/calidad.py --oir")


if __name__ == "__main__":
    main()
