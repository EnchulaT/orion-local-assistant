"""Graba el corpus de voz de BMO (frases del usuario, en su ambiente real).

Lee benchmarks/corpus/frases.txt (formato `tipo|texto`) y, por cada frase, graba entre
dos Enter. Guarda NNN_tipo.wav (16 kHz, mono, int16) y actualiza corpus.csv con las
columnas archivo,texto,tipo. Usa el mismo micrófono y tasa que el agente.

Uso:
    ./venv/bin/python benchmarks/grabar_corpus.py              # retoma donde quedó
    ./venv/bin/python benchmarks/grabar_corpus.py --desde 21   # regraba desde la frase 21
    ./venv/bin/python benchmarks/grabar_corpus.py --solo 6 16  # regraba solo esas frases
"""
import argparse
import csv
import re
import sys
import time
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import scipy.signal  # noqa: E402
import audio  # noqa: F401,E402  (antes que sounddevice: sin cliente JACK)
import sounddevice as sd  # noqa: E402

from audio.device_utils import resolve_input_device  # noqa: E402
from audio.fast_recorder import _downsample_to_16k, choose_input_samplerate_cached  # noqa: E402

TIPOS = ("comando", "pregunta", "pausa", "tv")
DIR_CORPUS = RAIZ / "benchmarks" / "corpus"
PICO_MINIMO = 0.05  # por debajo de esto el micrófono suele estar lejos o muy bajo

AVISOS_TIPO = {
    "pausa": "Haz una pausa de ~1 segundo donde dice '…'.",
    "tv": "Esta serie se graba con la TV encendida a volumen normal.",
}


def parsear_frases(lineas):
    """Devuelve [(tipo, texto)] ignorando líneas vacías y comentarios (#)."""
    frases = []
    for n, linea in enumerate(lineas, start=1):
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        tipo, sep, texto = linea.partition("|")
        tipo, texto = tipo.strip(), texto.strip()
        if not sep or tipo not in TIPOS or not texto:
            raise ValueError(f"línea {n} inválida (se espera 'tipo|texto' con tipo en {TIPOS}): {linea!r}")
        frases.append((tipo, texto))
    return frases


def texto_referencia(texto):
    """Texto esperado para el WER: sin las marcas de pausa '…' y con espacios colapsados."""
    return re.sub(r"\s+", " ", texto.replace("…", " ")).strip()


def nombre_archivo(indice, tipo):
    return f"{indice:03d}_{tipo}.wav"


def leer_csv(ruta):
    if not ruta.exists():
        return {}
    with open(ruta, encoding="utf-8", newline="") as f:
        return {fila["archivo"]: fila for fila in csv.DictReader(f)}


def frases_orion():
    with (DIR_CORPUS / "orion.tsv").open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f, delimiter="\t"))
    if len(filas) != 200 or any(r["id"] != f"{i:03d}" or not r["esperado"]
                               for i, r in enumerate(filas, start=1)):
        raise ValueError("El conjunto de Orión debe tener 200 casos numerados y etiquetados.")
    return parsear_frases(f'{r["tipo"]}|{r["texto"]}' for r in filas)


def escribir_csv(ruta, filas):
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["archivo", "texto", "tipo", "sesion"])
        w.writeheader()
        for archivo in sorted(filas):
            w.writerow(filas[archivo])


def quitar_dc(audio, r=0.99):
    """Bloqueador de continua (filtro paso-alto de ~25 Hz). El micrófono USB produce un
    desfase DC que decae tras abrir el stream; no es audible pero dispara VAD y energía.
    El estado inicial se fija en la primera muestra para no crear un escalón artificial."""
    audio = np.asarray(audio, dtype=np.float32)
    if len(audio) == 0:
        return audio
    b, a = [1.0, -1.0], [1.0, -r]
    zi = scipy.signal.lfilter_zi(b, a) * audio[0]
    salida, _ = scipy.signal.lfilter(b, a, audio, zi=zi)
    return salida.astype(np.float32)


def guardar_wav(ruta, audio_float, samplerate):
    audio, tasa = _downsample_to_16k(quitar_dc(audio_float), samplerate)
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(ruta), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(tasa)
        wf.writeframes(pcm.tobytes())


def grabar_una(samplerate, dispositivo):
    """Graba hasta que el usuario pulse Enter; devuelve audio float32 mono."""
    trozos = []

    def cb(indata, frames, tiempo, estado):
        trozos.append(indata[:, 0].copy())

    input("   Enter para EMPEZAR a grabar... ")
    with sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", device=dispositivo, callback=cb):
        # Al abrir el stream el micrófono USB suele dar un golpe a escala completa en
        # los primeros ~0.2 s: se descarta y solo después se avisa que se puede hablar.
        time.sleep(0.4)
        trozos.clear()
        input("   ● GRABANDO: habla ahora. Enter para TERMINAR... ")
    return np.concatenate(trozos) if trozos else np.zeros(0, np.float32)


def main():
    ap = argparse.ArgumentParser(description="Graba el corpus de voz de BMO.")
    ap.add_argument("--frases", default=str(DIR_CORPUS / "frases.txt"))
    ap.add_argument("--orion", action="store_true", help="200 frases etiquetadas, sin reemplazar grabaciones")
    ap.add_argument("--listar", action="store_true", help="solo mostrar el guion, sin abrir el micrófono")
    ap.add_argument("--desde", type=int, default=None, help="regraba desde la frase N (1 = primera)")
    ap.add_argument("--solo", type=int, nargs="+", default=None, help="regraba solo estas frases (ej. --solo 6 16 23)")
    ap.add_argument("--sesion", default=None,
                    help="identificador de la sesión de grabación (por defecto, la hora actual)")
    args = ap.parse_args()

    if args.orion:
        frases = frases_orion()
    else:
        with open(args.frases, encoding="utf-8") as f:
            frases = parsear_frases(f)
    if args.listar:
        for i, (tipo, frase) in enumerate(frases, 1):
            print(i, tipo, frase)
        return

    from core.config import load_config
    config = load_config(RAIZ / "config.json")
    dispositivo = resolve_input_device(config)
    samplerate = choose_input_samplerate_cached(dispositivo, config.get("input_sample_rate"))
    print(f"Micrófono: {sd.query_devices(dispositivo, 'input')['name']} | {samplerate} Hz")
    print(f"{len(frases)} frases. Habla a la distancia a la que usas BMO, en tu ambiente normal.\n")

    ruta_csv = DIR_CORPUS / "corpus.csv"
    filas = leer_csv(ruta_csv)
    sesion = args.sesion or time.strftime("%Y%m%dT%H%M%S")
    print(f"Sesión de grabación: {sesion}", flush=True)
    tipo_anterior = None

    for i, (tipo, texto) in enumerate(frases, start=1):
        archivo = nombre_archivo(i, tipo)
        if args.orion and ((DIR_CORPUS / archivo).exists() or archivo in filas):
            continue
        if args.solo is not None:
            if i not in args.solo:
                continue
        elif args.desde is None and (DIR_CORPUS / archivo).exists():
            continue
        if args.desde is not None and i < args.desde:
            continue

        if tipo != tipo_anterior and tipo in AVISOS_TIPO:
            print(f"\n=== {AVISOS_TIPO[tipo]} ===")
        tipo_anterior = tipo

        while True:
            print(f"\n[{i}/{len(frases)}] ({tipo})  {texto}")
            audio = grabar_una(samplerate, dispositivo)
            pico = float(np.max(np.abs(audio))) if len(audio) else 0.0
            segundos = len(audio) / samplerate
            print(f"   {segundos:.1f} s, pico {pico:.3f}")
            if pico < PICO_MINIMO:
                print("   ⚠ Nivel muy bajo: ¿estás lejos del micrófono? Conviene repetir.")
            if input("   Enter = guardar, r = repetir: ").strip().lower() != "r":
                break

        guardar_wav(DIR_CORPUS / archivo, audio, samplerate)
        filas[archivo] = {"archivo": archivo, "texto": texto_referencia(texto), "tipo": tipo,
                          "sesion": sesion}
        escribir_csv(ruta_csv, filas)

    print(f"\nListo. {len(filas)} grabaciones en {DIR_CORPUS}")


if __name__ == "__main__":
    main()
