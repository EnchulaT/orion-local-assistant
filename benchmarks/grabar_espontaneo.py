"""C04: graba habla espontánea (muletillas, vacilaciones, autocorrecciones) en español colombiano.

Te da un tema o situación y hablas libremente 5-20 s, como le hablarías a Orión sin preparar nada
(no leas: se pierde justo lo que se busca). Después escribes lo que dijiste LITERAL, con las
muletillas («eh», «o sea», «mmm») y las autocorrecciones («ponme... no, quítame»). Se guarda aparte
el texto normalizado para el WER, sin tocar el corpus de frases leídas.

    ./venv/bin/python benchmarks/grabar_espontaneo.py            # retoma donde quedó
    ./venv/bin/python benchmarks/grabar_espontaneo.py --listar   # solo los temas
"""
import argparse
import csv
import re
import sys
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

DIR_ESPONTANEO = RAIZ / "benchmarks" / "corpus" / "espontaneo"
CAMPOS = ["archivo", "tema", "literal", "normalizado", "sesion"]
TEMAS = [
    "Pídele a Orión que te recuerde algo, pero dudando de la hora y corrigiéndote.",
    "Dile que abra algo (una app o un sitio) y cámbialo de opinión a la mitad.",
    "Pregúntale por el clima de hoy, pero empieza mal la frase y reformúlala.",
    "Pídele que busque algo que no recuerdas bien cómo se llama.",
    "Cuéntale rápido qué tienes que hacer mañana, como pensando en voz alta.",
    "Pídele que ponga música o un video, con muletillas («o sea», «como que»).",
    "Dile algo para que lo recuerde, a medias, y agrégale un detalle después.",
    "Pregúntale algo de cultura general que se te acaba de ocurrir.",
    "Pídele que prenda o apague algo de la casa o la tele, con prisa.",
    "Quéjate de algo del computador en voz alta y luego pídele ayuda.",
    "Pídele dos cosas seguidas, equivocándote en la primera.",
    "Habla con él como con un amigo: saludo informal y una pregunta cualquiera.",
]
# Muletillas que no cuentan para el WER normalizado (el literal las conserva).
_MULETILLAS = re.compile(r"\b(?:eh+|em+|mm+|mmm+|ah+|este|o sea|pues)\b", re.I)


def normalizar(literal):
    """Minúsculas, sin tildes (ni ñ→n) ni puntuación, sin muletillas ni marcas de corte («...», «—»)."""
    t = unicodedata.normalize("NFKD", literal.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = _MULETILLAS.sub(" ", t)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def leer_csv(ruta):
    if not ruta.exists():
        return {}
    with ruta.open(encoding="utf-8", newline="") as f:
        return {r["archivo"]: r for r in csv.DictReader(f)}


def escribir_csv(ruta, filas):
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        for k in sorted(filas):
            w.writerow(filas[k])


def main():
    ap = argparse.ArgumentParser(description="Graba habla espontánea para el corpus de Orión (C04).")
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--sesion", default=None)
    args = ap.parse_args()
    if args.listar:
        for i, t in enumerate(TEMAS, 1):
            print(i, t)
        return
    import sounddevice as sd
    from benchmarks.grabar_corpus import grabar_una, guardar_wav, PICO_MINIMO
    from audio.device_utils import resolve_input_device
    from audio.fast_recorder import choose_input_samplerate_cached
    from core.config import load_config
    import numpy as np
    config = load_config(RAIZ / "config.json")
    dispositivo = resolve_input_device(config)
    tasa = choose_input_samplerate_cached(dispositivo, config.get("input_sample_rate"))
    DIR_ESPONTANEO.mkdir(parents=True, exist_ok=True)
    ruta_csv = DIR_ESPONTANEO / "espontaneo.csv"
    filas = leer_csv(ruta_csv)
    sesion = args.sesion or time.strftime("%Y%m%dT%H%M%S")
    print(f"Micrófono: {sd.query_devices(dispositivo, 'input')['name']} | {tasa} Hz | sesión {sesion}")
    print("Habla libre, sin leer. Si te equivocas, sigue: las autocorrecciones son lo que buscamos.\n")
    for i, tema in enumerate(TEMAS, 1):
        archivo = f"esp_{i:03d}.wav"
        if archivo in filas:
            continue
        while True:
            print(f"\n[{i}/{len(TEMAS)}] {tema}")
            audio = grabar_una(tasa, dispositivo)
            pico = float(np.max(np.abs(audio))) if len(audio) else 0.0
            print(f"   {len(audio) / tasa:.1f} s, pico {pico:.3f}")
            if pico < PICO_MINIMO:
                print("   ⚠ Nivel muy bajo: conviene repetir.")
            if input("   Enter = seguir, r = repetir: ").strip().lower() != "r":
                break
        guardar_wav(DIR_ESPONTANEO / archivo, audio, tasa)
        literal = input("   Escribe LO QUE DIJISTE, literal, con muletillas y correcciones: ").strip()
        filas[archivo] = {"archivo": archivo, "tema": tema, "literal": literal,
                          "normalizado": normalizar(literal), "sesion": sesion}
        escribir_csv(ruta_csv, filas)
    print(f"\nListo. {len(filas)} grabaciones en {DIR_ESPONTANEO}")


if __name__ == "__main__":
    main()
