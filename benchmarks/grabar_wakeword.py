"""Graba clips para evaluar y ajustar el wake word de BMO con TU voz.

Cuatro modos de grabación:

    positivos   Dices la frase de activación (--frase "bmo" / "oye bmo" / "hey bmo").
    parecidas   Dices palabras que suenan parecido (para medir falsas activaciones).
    ambiente    Graba ruido normal de tu casa (TV, conversación ajena...) SIN decir la frase.
    tanda       Manos libres, por distancias: un pitido cada ~3,5 s = di la frase. Sin teclado, así
                sirve lejos de la pantalla. Cada distancia va a positivos/<frase>_<distancia>/.

Uso:
    ./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "bmo"
    ./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "oye bmo"
    ./venv/bin/python benchmarks/grabar_wakeword.py positivos --frase "hey bmo"
    ./venv/bin/python benchmarks/grabar_wakeword.py parecidas                      # rimas en -imo/-ino, 3 veces
    ./venv/bin/python benchmarks/grabar_wakeword.py parecidas --palabras "timo, cochino" --veces 5
    ./venv/bin/python benchmarks/grabar_wakeword.py ambiente --segundos 180
    ./venv/bin/python benchmarks/grabar_wakeword.py tanda --frase "Orión"          # ~300, 5 distancias

Los clips quedan en benchmarks/wakeword/ (16 kHz, mono, 16 bits, con bloqueo de DC).
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402

DIR_WAKE = RAIZ / "benchmarks" / "wakeword"
SEGUNDOS_CLIP = 2.0
PICO_MINIMO = 0.05
COLA_PITIDO_S = 0.2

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

PARECIDAS_ORION = "avión,camión,opinión,razón,oración,Oriol,Oriel,corazón,Oriónides,un guion,oye Ramón"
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


def _sonido():
    import audio  # noqa: F401 (desactiva JACK antes de cargar sounddevice)
    import sounddevice
    return sounddevice


def guardar_wav(ruta, muestras, tasa):
    from benchmarks.grabar_corpus import guardar_wav as guardar
    guardar(ruta, muestras, tasa)


def nombre_clip(indice):
    return f"{indice:03d}.wav"


def grabar_fijo(samplerate, dispositivo, segundos=SEGUNDOS_CLIP):
    """Un Enter, descarta el golpe inicial del stream, avisa y graba `segundos`."""
    sd = _sonido()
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
    existentes = max((int(f.stem) for f in destino.glob("*.wav") if f.stem.isdigit()), default=0)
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


def modo_ambiente(segundos, samplerate, dispositivo, carpeta=DIR_WAKE):
    sd = _sonido()
    destino = carpeta / "ambiente"
    destino.mkdir(parents=True, exist_ok=True)
    print("Deja el ruido normal de tu casa (TV, voces, ventilador...). NO digas la frase de activación.")
    input(f"Enter para grabar {segundos:.0f} s... ")
    audio = sd.rec(int((segundos + 0.4) * samplerate), samplerate=samplerate, channels=1,
                   dtype="float32", device=dispositivo, blocking=True)[:, 0]
    audio = audio[int(0.4 * samplerate):]
    ultimo = max((int(f.stem) for f in destino.glob("*.wav") if f.stem.isdigit()), default=0)
    ruta = destino / nombre_clip(ultimo + 1)
    guardar_wav(ruta, audio, samplerate)
    print(f"Guardado {ruta}")


# Bloques de la tanda: (carpeta, instrucción, cuántas). ~300 en total, ~20 minutos.
TANDA = [
    ("50cm", "a medio metro del micrófono, voz normal", 60),
    ("1_5m", "a metro y medio, voz normal", 60),
    ("3m", "a unos 3 metros, voz normal (como llamando desde la cama o la puerta)", 60),
    ("lejos", "en la otra punta de la habitación, voz un poco más fuerte", 60),
    ("bajito_de_lado", "a 1-2 metros, mirando hacia otro lado o en voz baja", 60),
]
SEGUNDOS_TANDA = 2.5
PAUSA_TANDA = 1.0          # entre el fin de una ventana y el pitido siguiente
PICO_VACIO = 0.004         # por debajo, no dijiste nada: no se guarda


def pitido(samplerate_salida=48000, hz=880, ms=120, volumen=0.25):
    sd = _sonido()
    t = np.arange(int(samplerate_salida * ms / 1000)) / samplerate_salida
    onda = np.sin(2 * np.pi * hz * t) * volumen * np.minimum(1, np.minimum(t, t[::-1]) / 0.01)
    sd.play(onda.astype(np.float32), samplerate_salida, blocking=True)


def modo_tanda(frase, samplerate, dispositivo, solo=None, n=None, carpeta=DIR_WAKE):
    """Graba por bloques de distancia sin teclado: pitido → 2,5 s de grabación → siguiente."""
    sd = _sonido()
    bloques = [b for b in TANDA if not solo or b[0] in solo]
    total = sum(n or c for _, _, c in bloques)
    print(f"Tanda de «{frase}»: {len(bloques)} distancias, {total} repeticiones (~{total * 4 // 60} min).")
    print("Cierra el agente antes (si no, también se despierta). Ctrl+C para parar: lo grabado queda.\n")
    for nombre, instruccion, cuantas in bloques:
        cuantas = n or cuantas
        destino = carpeta / "positivos" / f"{slug(frase)}_{nombre}"
        destino.mkdir(parents=True, exist_ok=True)
        existentes = max((int(f.stem) for f in destino.glob("*.wav") if f.stem.isdigit()), default=0)
        print(f"=== {nombre}: {instruccion}. {cuantas} veces (ya hay {existentes}).")
        input("   Enter y ve a tu sitio: tienes 8 segundos antes del primer pitido... ")
        for k in range(8, 0, -1):
            print(f"\r   empieza en {k} ", end="", flush=True)
            time.sleep(1)
        print()
        guardados = 0
        for k in range(1, cuantas + 1):
            pitido()
            # La reverberación del aviso puede superar en nivel a la propia voz.
            time.sleep(COLA_PITIDO_S)
            trozos = []
            with sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", device=dispositivo,
                                callback=lambda indata, *_: trozos.append(indata[:, 0].copy())):
                time.sleep(SEGUNDOS_TANDA)
            audio = np.concatenate(trozos) if trozos else np.zeros(0, np.float32)
            pico = float(np.max(np.abs(audio))) if len(audio) else 0.0
            if pico >= PICO_VACIO:
                guardados += 1
                guardar_wav(destino / nombre_clip(existentes + guardados), audio, samplerate)
            print(f"\r   [{k}/{cuantas}] pico {pico:.3f}{'' if pico >= PICO_VACIO else ' (vacío, no se guarda)'}   ",
                  end="", flush=True)
            time.sleep(PAUSA_TANDA)
        print(f"\n   {guardados} guardados en {destino}\n")


def estado_tanda(carpeta, frase):
    """Verifica los WAV terminados sin iniciar PortAudio ni alterar los clips."""
    total = 0
    for nombre, _, _ in TANDA:
        ruta = carpeta / "positivos" / f"{slug(frase)}_{nombre}"
        validos = bajos = revisar = 0
        for fichero in ruta.glob("*.wav"):
            try:
                with wave.open(str(fichero), "rb") as flujo:
                    n = flujo.getnframes()
                    if (flujo.getframerate(), flujo.getnchannels(), flujo.getsampwidth()) != (16000, 1, 2) or not 0 < n <= 48000:
                        revisar += 1
                        continue
                    datos = flujo.readframes(n)
                if len(datos) != n * 2:
                    revisar += 1
                    continue
                muestras = np.frombuffer(datos, dtype="<i2")[int(16000 * COLA_PITIDO_S):]
                if not muestras.size:
                    revisar += 1
                    continue
                pico = np.max(np.abs(muestras.astype(np.int32))) / 32768
                validos += 1
                bajos += int(pico < PICO_MINIMO)
            except (EOFError, OSError, wave.Error):
                revisar += 1
        print(f"{nombre}: {validos} WAV completos, {bajos} con pico inferior a {PICO_MINIMO}, {revisar} por revisar")
        total += validos
    print("El control de pico excluye los primeros 200 ms por el pitido de las tandas antiguas.")
    print(f"Total de WAV completos para «{frase}»: {total}")


def main():
    ap = argparse.ArgumentParser(description="Graba clips para ajustar el wake word.")
    ap.add_argument("--evaluacion", action="store_true",
                    help="guarda los clips en un conjunto separado del entrenamiento")
    sub = ap.add_subparsers(dest="modo", required=True)
    estado = sub.add_parser("estado", help="comprueba las tandas guardadas sin abrir el micrófono")
    estado.add_argument("--frase", default="Orión")
    p = sub.add_parser("positivos")
    p.add_argument("--frase", required=True, help='lo que dices para despertar a BMO, ej. "oye bmo"')
    p.add_argument("--n", type=int, default=16, help="cuántos clips (por defecto 16)")
    q = sub.add_parser("parecidas")
    q.add_argument("--palabras", help='lista propia separada por comas, ej. "timo, cochino" '
                                      '(por defecto: palabras en -imo/-ino)')
    q.add_argument("--orion", action="store_true", help="negativos para Orión")
    q.add_argument("--veces", type=int, default=3, help="cuántas veces cada palabra (por defecto 3)")
    a = sub.add_parser("ambiente")
    a.add_argument("--segundos", type=float, default=180.0)
    t = sub.add_parser("tanda")
    t.add_argument("--frase", default="Orión")
    t.add_argument("--solo", help="solo estas distancias, separadas por comas: " + ", ".join(b[0] for b in TANDA))
    t.add_argument("--n", type=int, help="repeticiones por distancia (por defecto 60)")
    args = ap.parse_args()
    os.umask(0o077)
    carpeta = DIR_WAKE / "evaluacion" if args.evaluacion else DIR_WAKE

    if args.modo == "estado":
        estado_tanda(carpeta, args.frase)
        return

    sd = _sonido()
    from audio.device_utils import resolve_input_device
    from audio.fast_recorder import choose_input_samplerate_cached
    from core.config import load_config       # con config.local.json (el micrófono de esta máquina)
    config = load_config(str(RAIZ / "config.json"))
    dispositivo = resolve_input_device(config)
    samplerate = choose_input_samplerate_cached(dispositivo, config.get("input_sample_rate"))
    print(f"Micrófono: {sd.query_devices(dispositivo, 'input')['name']} | {samplerate} Hz\n")

    if args.modo == "positivos":
        textos = [(args.frase, VARIACIONES[i % len(VARIACIONES)]) for i in range(args.n)]
        modo_clips(carpeta / "positivos" / slug(args.frase), textos, "Di", samplerate, dispositivo)
    elif args.modo == "tanda":
        modo_tanda(args.frase, samplerate, dispositivo, args.solo.split(",") if args.solo else None,
                   args.n, carpeta)
    elif args.modo == "parecidas":
        modo_clips(carpeta / "parecidas", lista_parecidas(PARECIDAS_ORION if args.orion else args.palabras,
                   args.veces), "Di", samplerate, dispositivo)
    else:
        modo_ambiente(args.segundos, samplerate, dispositivo, carpeta)
    print("\nListo.")


if __name__ == "__main__":
    main()
