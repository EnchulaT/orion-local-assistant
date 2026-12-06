"""Referencia real de BMO para clonar con Qwen3-TTS: las mejores frases aprobadas, juntas (~25 s).

El modo ICL de Qwen3-TTS (referencia + su transcripción) acepta hasta 30 s. Las frases se eligen por
parecido con la huella de BMO y se igualan de volumen: una referencia que mezcla niveles y ruidos
hace que el clonador copie también eso (medido el 2026-12-04). Por eso conviene que todas vengan
del mismo episodio (`origen`).

    ./venv/bin/python -m voz_bmo.sinteticas.referencia [--origen AT_T05_Be-More] [--segundos 25]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

REF = RAIZ / "models" / "tts" / "ref"
DUR_MIN, DUR_MAX = 1.5, 7.0
SILENCIO_S = 0.3
NIVEL_RMS = 0.08


def candidatas(origen=None):
    """[(clip, texto, duración)] aprobadas, sin marcas de calidad, del origen dado (prefijo del archivo)."""
    from voz_bmo.extraer_bmo import REVISION
    from voz_bmo.preparar import DATOS, TRANSCRIPCIONES
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    rev = json.loads(REVISION.read_text(encoding="utf-8"))
    calidad_json = DATOS / "calidad.json"
    calidad = json.loads(calidad_json.read_text(encoding="utf-8")) if calidad_json.exists() else {}
    out = []
    for clip, r in rev.items():
        t = trans.get(clip, {})
        if r["estado"] != "ok" or not DUR_MIN <= t.get("duracion", 0) <= DUR_MAX:
            continue
        if origen and not t.get("origen", "").startswith(origen):
            continue
        if calidad.get(clip, {}).get("motivos"):
            continue
        out.append((clip, r["texto"], t["duracion"]))
    return out


def armar(n_segundos=25.0, origen=None, salida=None):
    """Escribe la referencia (.wav a 22 050 Hz + .txt) y devuelve (ruta, transcripción)."""
    from voz_bmo.extraer_bmo import Huella
    from voz_bmo.preparar import CLIPS, CLIPS16, SR_VAD, SR_VOZ, guardar_wav, leer_audio
    huella = Huella()
    centroide = np.load(RAIZ / "models" / "tts" / "centroide_bmo.npy")
    puntuadas = sorted(((float(huella(leer_audio(CLIPS16 / f"{c}.wav", SR_VAD)) @ centroide), c, t, d)
                        for c, t, d in candidatas(origen)), reverse=True)
    if not puntuadas:
        raise SystemExit("No hay frases aprobadas que sirvan de referencia" + (f" de {origen}" if origen else ""))
    partes, textos, total = [], [], 0.0
    silencio = np.zeros(int(SILENCIO_S * SR_VOZ), np.float32)
    for _sim, clip, texto, dur in puntuadas:
        if total + dur > n_segundos:
            continue
        a = leer_audio(CLIPS / f"{clip}.wav", SR_VOZ)
        a = a * (NIVEL_RMS / max(float(np.sqrt(np.mean(a ** 2))), 1e-4))
        partes += [a, silencio]
        textos.append(texto.strip())
        total += dur + SILENCIO_S
    audio = np.clip(np.concatenate(partes[:-1]), -1, 1)
    salida = Path(salida or REF / f"ref_real_{int(n_segundos)}s{'_' + origen if origen else ''}.wav")
    salida.parent.mkdir(parents=True, exist_ok=True)
    guardar_wav(salida, audio, SR_VOZ)
    transcripcion = " ".join(textos)
    salida.with_suffix(".txt").write_text(transcripcion + "\n", encoding="utf-8")
    print(f"Referencia: {len(textos)} frases, {len(audio) / SR_VOZ:.1f} s -> {salida} "
          f"(parecido medio {np.mean([p[0] for p in puntuadas[:len(textos)]]):.3f})")
    return salida, transcripcion


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--origen", help="solo frases de episodios cuyo archivo empiece así")
    ap.add_argument("--segundos", type=float, default=25.0)
    args = ap.parse_args()
    armar(args.segundos, args.origen)


if __name__ == "__main__":
    main()
