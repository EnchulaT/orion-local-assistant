#!/usr/bin/env python3
"""Hereda la revisión a mano de un episodio viejo (YouTube) a su versión nueva (mejor audio).

Cuando el mismo episodio vuelve con mejor audio, sus frases nuevas caen en los mismos instantes que
las ya revisadas. Para cada frase nueva sin revisar se busca la vieja que más se solapa (tras alinear
los dos audios por su envolvente de energía) y:
  - si la vieja se aceptó a mano, se solapan ≥ 80 % y whisper oye en la nueva casi lo mismo que el
    texto corregido (WER ≤ 0,2), se acepta con el texto corregido;
  - si la vieja se descartó a mano y se solapan ≥ 50 %, se descarta (era otra voz, ruido, etc.).
Lo demás queda para revisar.py. Las decisiones llevan "auto": "heredada:<clip viejo>".

    ./venv/bin/python voz_bmo/heredar_revision.py --nuevo AT_T05_BMO-Lost_es --viejo "Temporada 5 - 17"
    ./venv/bin/python voz_bmo/heredar_revision.py --todos      # empareja por duración (±3 s)
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from benchmarks.metricas import calcular_wer  # noqa: E402
from voz_bmo.examen_metricas import numeros_a_palabras  # noqa: E402

DATOS = RAIZ / "voz_bmo" / "datos"
NUEVOS = DATOS / "episodios_limpio"
VIEJOS = DATOS / "episodios_limpio_youtube"
SR_ENV = 100                # envolvente: 100 valores por segundo
MAX_DESFASE_S = 60.0
LOCAL_S = 3.0               # ajuste fino por frase
IOU_OK, IOU_DESCARTE, WER_MAX = 0.8, 0.5, 0.2


def envolvente(audio16):
    n = len(audio16) // (16000 // SR_ENV)
    a = audio16[:n * (16000 // SR_ENV)].reshape(n, -1)
    e = np.log10(np.sqrt(np.mean(a ** 2, axis=1)) + 1e-4)
    return (e - e.mean()) / (e.std() or 1.0)


def desfase(e_viejo, e_nuevo, max_s=MAX_DESFASE_S):
    """Segundos a sumar a un tiempo del viejo para caer en el nuevo (correlación cruzada)."""
    m = int(max_s * SR_ENV)
    mejor, arg = -np.inf, 0
    for d in range(-m, m + 1, 2):
        a, b = (e_viejo[:len(e_viejo) - d], e_nuevo[d:]) if d >= 0 else (e_viejo[-d:], e_nuevo[:len(e_nuevo) + d])
        n = min(len(a), len(b))
        if n < SR_ENV * 30:
            continue
        c = float(np.dot(a[:n], b[:n]) / n)
        if c > mejor:
            mejor, arg = c, d
    return arg / SR_ENV, mejor


def ajuste_local(e_viejo, e_nuevo, t0, t1, base, radio=LOCAL_S):
    """Desfase fino de una frase: su envolvente vieja contra el nuevo alrededor de t0 + base."""
    i0, i1 = int(t0 * SR_ENV), int(t1 * SR_ENV)
    trozo = e_viejo[i0:i1]
    if len(trozo) < 20:
        return base
    mejor, arg = -np.inf, base
    for d in np.arange(-radio, radio + 1e-9, 1 / SR_ENV):
        j0 = int((t0 + base + d) * SR_ENV)
        if j0 < 0 or j0 + len(trozo) > len(e_nuevo):
            continue
        c = float(np.dot(trozo - trozo.mean(), e_nuevo[j0:j0 + len(trozo)] - e_nuevo[j0:j0 + len(trozo)].mean()))
        if c > mejor:
            mejor, arg = c, base + d
    return arg


def iou(a, b):
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union > 0 else 0.0


def wer_textos(a, b):
    return calcular_wer(numeros_a_palabras(a), numeros_a_palabras(b))


def decidir(viejo, iou_v, texto_nuevo):
    """Decisión heredada ({estado, texto}) o None. viejo: {"estado", "texto"} de la revisión humana."""
    if viejo["estado"] == "ok" and iou_v >= IOU_OK and wer_textos(viejo["texto"], texto_nuevo) <= WER_MAX:
        return {"estado": "ok", "texto": viejo["texto"]}
    if viejo["estado"] == "descartado" and iou_v >= IOU_DESCARTE:
        return {"estado": "descartado", "texto": texto_nuevo}
    return None


def duracion(ruta):
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout)


def parejas_por_duracion(tol=3.0):
    viejos = {p: duracion(p) for p in VIEJOS.glob("*") if p.suffix in {".wav", ".flac"}}
    for n in sorted(NUEVOS.glob("*")):
        if n.suffix not in {".wav", ".flac"}:
            continue
        dn = duracion(n)
        cand = [(abs(dv - dn), v) for v, dv in viejos.items() if abs(dv - dn) <= tol]
        if cand:
            yield n, min(cand)[1]


def heredar(nuevo, viejo, trans, revision):
    from voz_bmo.preparar import SR_VAD, leer_audio
    en, ev = envolvente(leer_audio(nuevo, SR_VAD)), envolvente(leer_audio(viejo, SR_VAD))
    base, corr = desfase(ev, en)
    print(f"\n[{nuevo.name}] <- [{viejo.name}]: desfase {base:+.2f} s (correlación {corr:.2f})", flush=True)
    # Clips viejos con decisión humana (sin "auto"), por el nombre del archivo de origen.
    viejos = [(c, trans[c]) for c, r in revision.items()
              if not r.get("auto") and c in trans and Path(trans[c].get("origen", "")).stem == viejo.stem
              and "inicio" in trans[c]]
    viejos_mov = []
    for c, t in viejos:
        d = ajuste_local(ev, en, t["inicio"], t["fin"], base)
        viejos_mov.append((c, (t["inicio"] + d, t["fin"] + d)))
    nuevos = [(c, t) for c, t in trans.items() if t.get("origen") == nuevo.name and c not in revision]
    decisiones, cuenta = {}, {"ok": 0, "descartado": 0, "sin": 0}
    for c, t in nuevos:
        tramo = (t["inicio"], t["fin"])
        mejor = max(((iou(tramo, tv), cv) for cv, tv in viejos_mov), default=(0.0, None))
        d = decidir(revision[mejor[1]], mejor[0], t["texto"]) if mejor[1] else None
        if d is None:
            cuenta["sin"] += 1
            continue
        decisiones[c] = {**d, "auto": f"heredada:{mejor[1]}"}
        cuenta[d["estado"]] += 1
    print(f"  {len(viejos)} frases viejas revisadas a mano, {len(nuevos)} nuevas sin revisar: "
          f"{cuenta['ok']} aceptadas, {cuenta['descartado']} descartadas, {cuenta['sin']} quedan para oír.")
    return decisiones


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nuevo", help="parte del nombre del episodio nuevo (en episodios_limpio/)")
    ap.add_argument("--viejo", help="parte del nombre del episodio viejo (en episodios_limpio_youtube/)")
    ap.add_argument("--todos", action="store_true", help="emparejar por duración todos los episodios")
    ap.add_argument("--simular", action="store_true", help="no escribir revision.json")
    args = ap.parse_args()
    from voz_bmo.extraer_bmo import REVISION
    from voz_bmo.preparar import TRANSCRIPCIONES
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    revision = json.loads(REVISION.read_text(encoding="utf-8"))
    if args.todos:
        parejas = list(parejas_por_duracion())
    elif args.nuevo and args.viejo:
        buscar = lambda carpeta, s: next(p for p in carpeta.glob("*") if s in p.name)
        parejas = [(buscar(NUEVOS, args.nuevo), buscar(VIEJOS, args.viejo))]
    else:
        ap.error("usa --todos o --nuevo y --viejo")
    todas = {}
    for n, v in parejas:
        todas.update(heredar(n, v, trans, revision))
    if todas and not args.simular:
        shutil.copy2(REVISION, REVISION.with_name(f"revision.json.bak-heredar-{datetime.now():%H%M}"))
        actual = json.loads(REVISION.read_text(encoding="utf-8"))
        for c, r in todas.items():
            actual.setdefault(c, r)
        REVISION.write_text(json.dumps(actual, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nTotal heredadas: {len(todas)}" + (" (simulado)" if args.simular else ""))


if __name__ == "__main__":
    main()
