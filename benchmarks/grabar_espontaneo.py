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
    "Pídele que mande o lea un mensaje de WhatsApp, sin acordarte del nombre de la persona.",
    "Pídele que te diga qué recordatorios tienes, pero primero piensa en voz alta qué querías.",
    "Pídele que cancele o cambie un recordatorio, dudando de cuál era.",
    "Pregúntale cuánto es una cuenta (una multiplicación o un porcentaje), con prisa.",
    "Pídele que suba o baje el volumen, equivocándote de dirección y corrigiéndote.",
    "Pídele que ponga un temporizador, cambiando el tiempo a mitad de frase.",
    "Pregúntale por un partido o un resultado deportivo, sin saber bien el equipo.",
    "Pídele que busque una receta o cómo se hace algo, con muletillas.",
    "Pídele que busque una noticia reciente, empezando la frase de dos maneras.",
    "Dile que pause o siga la música, hablando medio dormido o desganado.",
    "Pídele que cierre una aplicación o ventana, recordando a medias su nombre.",
    "Pídele que te lea o resuma algo que acabas de decir antes, como si no estuvieras seguro.",
    "Pídele una opinión o recomendación (una serie, una canción) con mucha duda.",
    "Dile que te ayude a decidir entre dos cosas, nombrándolas atropelladamente.",
    "Pregúntale qué hora es o qué día es, hablando bajito, como de noche.",
    "Pídele que apague el computador o la pantalla, y luego arrepiéntete.",
    "Cuéntale algo que te pasó hoy, de forma desordenada, y termina con una pregunta.",
    "Pídele que busque un lugar cercano (una farmacia, un restaurante) sin saber qué quieres.",
    "Pídele que recuerde un dato personal (una clave de la casa, un cumpleaños), corrigiendo un detalle.",
    "Habla mientras haces otra cosa (tecleas, cocinas) y pídele algo con interrupciones.",
    "Pídele que te despierte o te avise a una hora, pensando en voz alta cuánto vas a dormir.",
    "Pídele que traduzca o te diga cómo se dice algo en inglés, sin terminar la frase.",
    "Dile que se calle o que pare lo que está haciendo, con tono de fastidio.",
    "Agradécele o regáñalo por algo, informal y con una jerga colombiana.",
    "Pídele el clima de otra ciudad, equivocándote de ciudad y corrigiéndote.",
    "Pídele que abra algo en la tele (YouTube, Spotify), dudando cuál de los dos.",
    "Pregúntale por tu agenda de mañana, empezando con «eh» y un silencio largo.",
    "Haz una pregunta larga y enredada, con dos ideas, y simplifícala al final.",
    "Pídele que repita lo último que dijo, sin acordarte bien qué fue.",
    "Dile un número de teléfono o una cifra con vacilaciones y repeticiones.",
    "Pídele ayuda con una tarea de la universidad, explicando el problema a medias.",
    "Pídele que guarde una lista (de mercado, de pendientes) diciendo los elementos poco a poco.",
    "Pregúntale si ya terminó un encargo que le diste, sin acordarte exactamente cuál.",
    "Pídele que te recuerde algo cuando llegues o vuelvas a casa, con muletillas.",
    "Habla con voz baja o cansada y pídele cualquier cosa sencilla.",
    "Cambia de tema a mitad de frase: empieza pidiendo una cosa y termina pidiendo otra.",
    "Di una orden y luego añade «no, mejor no» y dale una distinta.",
    "Pídele que te cuente un dato curioso o un chiste, con risa o pena en la voz.",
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
