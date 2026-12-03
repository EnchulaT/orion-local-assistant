"""Graba clips para evaluar y ajustar el wake word de BMO con TU voz.

Tres modos (cada clip: un Enter, hablas, y se corta solo a los 2 s):

    positivos   Dices la frase de activación (--frase "bmo" / "oye bmo" / "hey bmo").
    parecidas   Dices palabras que suenan parecido (para medir falsas activaciones).
    ambiente    Graba ruido normal de tu casa (TV, conversación ajena...) SIN decir la frase.

Uso:
    ./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "bmo"
    ./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "oye bmo"
    ./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "hey bmo"
    ./venv/bin/python benchmarks/grabar_wakeword.py parecidas                      # rimas en -imo/-ino, 3 veces
    ./venv/bin/python benchmarks/grabar_wakeword.py parecidas --palabras "timo, cochino" --veces 5
    ./venv/bin/python benchmarks/grabar_wakeword.py ambiente --segundos 180

Los clips quedan en benchmarks/wakeword/ (16 kHz, mono, 16 bits, con bloqueo de DC).
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402

from audio.device_utils import resolve_input_device  # noqa: E402
from audio.fast_recorder import choose_input_samplerate_cached  # noqa: E402
from benchmarks.grabar_corpus import guardar_wav  # noqa: E402

DIR_WAKE = RAIZ / "benchmarks" / "wakeword"
SEGUNDOS_CLIP = 2.0
PICO_MINIMO = 0.05

# Variaciones para que el modelo vea tu voz en condiciones distintas.
VARIACIONES = [
    "voz normal, mirando la pantalla",
    "voz normal, un poco más rápido",
    "un poco más suave, como si hubiera alguien durmiendo",
    "con ganas, como llamando a un amigo",
    "más lento y marcando cada sílaba",
    "inclinado hacia atrás en la silla (más lejos del micrófono)",
    "como si estuvieras haciendo otra cosa y lo dijeras de pasada",
    "voz normal, mirando hacia otro lado",
]

PARECIDAS = [
    "primo", "vamos", "bueno", "mono", "Vimo", "me lo", "bimbo", "Beto", "ven aquí",
    "oye Beto", "oye mono", "hey amigo", "BMW", "bebé", "memo", "Simón",
]
# Palabras en -imo/-ino que dispararon a BMO en uso real (2026-12-03, frente a la TV).
PARECIDAS_RIMA = [
    "primo", "timo", "cochino", "pueblerino", "mismo", "mínimo", "camino", "vecino", "pepino",
    "destino", "chino", "fino", "Tino", "Mimo", "Bimbo", "vino", "molino", "padrino",
]


def lista_parecidas(palabras=None, veces=1):
    """Textos a grabar en modo parecidas: `palabras` («a, b, c») o la lista de rimas, `veces` cada una."""
    base = [p.strip() for p in palabras.split(",") if p.strip()] if palabras else PARECIDAS_RIMA
    return [(t, f"vez {k + 1} de {veces}" if veces > 1 else "") for t in base for k in range(max(1, veces))]


def slug(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_") or "frase"


def nombre_clip(indice):
    return f"{indice:03d}.wav"


def grabar_fijo(samplerate, dispositivo, segundos=SEGUNDOS_CLIP):
    """Un Enter, descarta el golpe inicial del stream, avisa y graba `segundos`."""
    trozos = []

    def cb(indata, frames, tiempo, estado):
        trozos.append(indata[:, 0].copy())

    input("   Enter, y habla cuando veas ● ... ")
    with sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", device=dispositivo, callback=cb):
        time.sleep(0.4)
        trozos.clear()
        print("   ● HABLA", flush=True)
        time.sleep(segundos)
    return np.concatenate(trozos) if trozos else np.zeros(0, np.float32)


def modo_clips(destino, textos, etiqueta, samplerate, dispositivo):
    destino.mkdir(parents=True, exist_ok=True)
    existentes = len(list(destino.glob("*.wav")))
    print(f"Hay {existentes} clips en {destino}. Se agregan {len(textos)} más.\n")
    for k, (texto, nota) in enumerate(textos, start=1):
        indice = existentes + k
        while True:
            print(f"\n[{k}/{len(textos)}] {etiqueta}: «{texto}»" + (f"  ({nota})" if nota else ""))
            audio = grabar_fijo(samplerate, dispositivo)
            pico = float(np.max(np.abs(audio))) if len(audio) else 0.0
            print(f"   pico {pico:.3f}")
            if pico < PICO_MINIMO:
                print("   ⚠ Nivel muy bajo (¿lejos del micrófono?). Se repite.")
                continue
            r = input("   Enter = guardar, r = repetir: ").strip().lower()
            if r != "r":
                break
        guardar_wav(destino / nombre_clip(indice), audio, samplerate)


def modo_ambiente(segundos, samplerate, dispositivo):
    destino = DIR_WAKE / "ambiente"
    destino.mkdir(parents=True, exist_ok=True)
    print("Deja el ruido normal de tu casa (TV, voces, ventilador...). NO digas la frase de activación.")
    input(f"Enter para grabar {segundos:.0f} s... ")
    audio = sd.rec(int((segundos + 0.4) * samplerate), samplerate=samplerate, channels=1,
                   dtype="float32", device=dispositivo, blocking=True)[:, 0]
    audio = audio[int(0.4 * samplerate):]
    ruta = destino / f"{len(list(destino.glob('*.wav'))) + 1:03d}.wav"
    guardar_wav(ruta, audio, samplerate)
    print(f"Guardado {ruta}")


def main():
    ap = argparse.ArgumentParser(description="Graba clips para ajustar el wake word.")
    sub = ap.add_subparsers(dest="modo", required=True)
    p = sub.add_parser("positivos")
    p.add_argument("--frase", required=True, help='lo que dices para despertar a BMO, ej. "oye bmo"')
    p.add_argument("--n", type=int, default=16, help="cuántos clips (por defecto 16)")
    q = sub.add_parser("parecidas")
    q.add_argument("--palabras", help='lista propia separada por comas, ej. "timo, cochino" '
                                      '(por defecto: palabras en -imo/-ino)')
    q.add_argument("--veces", type=int, default=3, help="cuántas veces cada palabra (por defecto 3)")
    a = sub.add_parser("ambiente")
    a.add_argument("--segundos", type=float, default=180.0)
    args = ap.parse_args()

    config = json.load(open(RAIZ / "config.json", encoding="utf-8"))
    dispositivo = resolve_input_device(config)
    samplerate = choose_input_samplerate_cached(dispositivo, config.get("input_sample_rate"))
    print(f"Micrófono: {sd.query_devices(dispositivo, 'input')['name']} | {samplerate} Hz\n")

    if args.modo == "positivos":
        textos = [(args.frase, VARIACIONES[i % len(VARIACIONES)]) for i in range(args.n)]
        modo_clips(DIR_WAKE / "positivos" / slug(args.frase), textos, "Di", samplerate, dispositivo)
    elif args.modo == "parecidas":
        modo_clips(DIR_WAKE / "parecidas", lista_parecidas(args.palabras, args.veces), "Di", samplerate, dispositivo)
    else:
        modo_ambiente(args.segundos, samplerate, dispositivo)
    print("\nListo.")


if __name__ == "__main__":
    main()
