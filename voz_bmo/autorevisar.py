#!/usr/bin/env python3
"""Acepta solas las frases candidatas en las que whisper y Nemotron entienden lo mismo y la voz es de BMO.

La revisión a mano (`revisar.py`) queda solo para las dudosas. Una frase se acepta sola si:
  - whisper (texto de `transcripciones.json`) y Nemotron coinciden palabra por palabra (minúsculas,
    sin tildes ni puntuación, cifras en palabras) y tienen al menos 3 palabras;
  - dura entre 1 y 12 s;
  - se parece a BMO (huella WeSpeaker contra el centroide, la peor mitad en frases largas) al menos
    `--umbral-hablante`: coincidir en el texto no dice quién habla.

    ./venv/bin/python voz_bmo/autorevisar.py              # solo informa qué aceptaría
    ./venv/bin/python voz_bmo/autorevisar.py --aceptar    # escribe en revision.json (respaldo antes)
    ./venv/bin/python voz_bmo/autorevisar.py --auditar    # mide la regla contra la revisión humana

**No es fiable para aceptar sola** (auditoría del 2026-12-06 contra 890 frases de episodios revisadas a
mano): habría aceptado 56 de 386 buenas y dejado colar 61 de 504 descartadas (precisión ~48 %). La
huella WeSpeaker no separa a BMO de otros personajes del doblaje: las aceptadas tienen mediana 0,83 y
las descartadas 0,79; con umbral 0,88 la precisión sigue en 0,74. Por eso por defecto solo informa.
Para episodios ya revisados en otra versión, `heredar_revision.py` sí es fiable.

Con --aceptar escribe {"estado": "ok", "texto": <whisper>, "auto": "coinciden"} en revision.json.
"""
import argparse
import contextlib
import json
import re
import shutil
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.examen_metricas import numeros_a_palabras  # noqa: E402

UMBRAL_HABLANTE = 0.75     # BMO contra su centroide: p10 0,78; otras voces de episodios: p90 0,62
DUR_MIN, DUR_MAX = 1.0, 12.0
MIN_PALABRAS = 3


def _palabras(texto):
    t = unicodedata.normalize("NFD", numeros_a_palabras(texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s]", " ", t).split()


def coinciden(a, b):
    """True si los dos textos dicen lo mismo y tienen al menos 3 palabras."""
    pa, pb = _palabras(a), _palabras(b)
    return len(pa) >= MIN_PALABRAS and pa == pb


class Jueces:
    """Nemotron + huella de BMO, cargados una vez."""

    def __init__(self):
        import numpy as np
        from audio.stt_nemotron import NemotronSTT
        from core.config import load_config
        from voz_bmo.extraer_bmo import Huella
        cfg = load_config()
        self.stt = NemotronSTT(RAIZ / cfg["nemotron_dir"], idioma=cfg["nemotron_idioma"])
        self.huella = Huella()
        self.centroide = np.load(RAIZ / "models" / "tts" / "centroide_bmo.npy")

    def nemotron(self, ruta16):
        with contextlib.redirect_stdout(sys.stderr):
            return self.stt.transcribe(str(ruta16)) or ""

    def hablante(self, ruta16):
        from voz_bmo.extraer_bmo import similitud_frase
        from voz_bmo.preparar import SR_VAD, leer_audio
        return similitud_frase(leer_audio(ruta16, SR_VAD), self.huella, self.centroide)


def decidir(texto_whisper, texto_nemotron, duracion, parecido, umbral=UMBRAL_HABLANTE):
    """Motivo por el que NO se acepta sola (None = se acepta)."""
    if not DUR_MIN <= duracion <= DUR_MAX:
        return "duración"
    if not coinciden(texto_whisper, texto_nemotron):
        return "texto distinto"
    if parecido < umbral:
        return "hablante"
    return None


def auditar(trans, revision, jueces, umbral):
    """Corre la regla sobre lo ya revisado a mano: ¿qué aceptadas habría aceptado sola y qué descartadas se colarían?"""
    from voz_bmo.preparar import CLIPS16
    cuenta = {"ok": [0, 0], "descartado": [0, 0]}
    coladas = []
    for clip, r in sorted(revision.items()):
        if r.get("auto") or clip not in trans or not (CLIPS16 / f"{clip}.wav").exists():
            continue        # solo decisiones humanas
        ruta = CLIPS16 / f"{clip}.wav"
        # Para las aceptadas se compara con el texto corregido a mano (lo correcto); para las
        # descartadas, con el de whisper (lo que habría visto la regla).
        ref = r["texto"] if r["estado"] == "ok" else trans[clip]["texto"]
        motivo = decidir(ref, jueces.nemotron(ruta), trans[clip]["duracion"], jueces.hablante(ruta), umbral)
        cuenta[r["estado"]][0] += 1
        if motivo is None:
            cuenta[r["estado"]][1] += 1
            if r["estado"] == "descartado":
                coladas.append((clip, trans[clip]["texto"]))
    n, a = cuenta["ok"]
    print(f"Aceptadas a mano: {a}/{n} ({a / max(n, 1):.0%}) se habrían aceptado solas.")
    n, a = cuenta["descartado"]
    print(f"Descartadas a mano: {a}/{n} se habrían colado.")
    for clip, t in coladas:
        print(f"  colada: {clip}: «{t}»")
    return cuenta, coladas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo", help="solo las frases cuyo nombre empiece así")
    ap.add_argument("--umbral-hablante", type=float, default=UMBRAL_HABLANTE)
    ap.add_argument("--auditar", action="store_true", help="medir la regla contra la revisión humana")
    ap.add_argument("--aceptar", action="store_true", help="escribir las aceptadas en revision.json (no fiable)")
    args = ap.parse_args()

    from voz_bmo.extraer_bmo import REVISION
    from voz_bmo.preparar import CLIPS16, TRANSCRIPCIONES
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    revision = json.loads(REVISION.read_text(encoding="utf-8")) if REVISION.exists() else {}
    jueces = Jueces()
    if args.auditar:
        auditar(trans, revision, jueces, args.umbral_hablante)
        return

    pendientes = [c for c in sorted(trans) if c not in revision and (not args.solo or c.startswith(args.solo))
                  and (CLIPS16 / f"{c}.wav").exists()]
    aceptadas, motivos = {}, {}
    for clip in pendientes:
        ruta = CLIPS16 / f"{clip}.wav"
        tw = trans[clip]["texto"]
        tn = jueces.nemotron(ruta)
        motivo = decidir(tw, tn, trans[clip]["duracion"], jueces.hablante(ruta), args.umbral_hablante)
        if motivo is None:
            aceptadas[clip] = {"estado": "ok", "texto": tw, "auto": "coinciden"}
        else:
            motivos[motivo] = motivos.get(motivo, 0) + 1
        print(f"  {clip}: {'OK' if motivo is None else motivo:14s} «{tw}» / «{tn}»", flush=True)

    if aceptadas and args.aceptar:
        shutil.copy2(REVISION, REVISION.with_name(f"revision.json.bak-auto-{datetime.now():%H%M}"))
        # Releer antes de escribir: revisar.py puede haber guardado mientras tanto.
        actual = json.loads(REVISION.read_text(encoding="utf-8"))
        for clip, r in aceptadas.items():
            actual.setdefault(clip, r)
        REVISION.write_text(json.dumps(actual, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{'Aceptadas' if args.aceptar else 'Se aceptarían (sin --aceptar no escribo)'}: "
          f"{len(aceptadas)} de {len(pendientes)}. "
          f"Quedan para revisar.py: {len(pendientes) - len(aceptadas)} {motivos or ''}")


if __name__ == "__main__":
    main()
