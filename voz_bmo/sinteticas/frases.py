"""Frases para el corpus sintético: lo que BMO dice como asistente (horas, recordatorios, apps, búsquedas).

Cubren las palabras que faltan en los clips de los episodios: horas y números, nombres de apps en
inglés, frases de recordatorio y respuestas de búsqueda. Sin cifras (números en palabras), sin
repetidas y sin ninguna frase del examen (`voz_bmo/examen_frases.txt`), para no examinar con lo
entrenado. Si Ollama responde, se suman frases que genera el modelo de texto de `config.json`.

    ./venv/bin/python -m voz_bmo.sinteticas.frases 1500    # escribe voz_bmo/sinteticas/frases.txt
"""
import itertools
import json
import random
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.examen_metricas import numeros_a_palabras  # noqa: E402

SALIDA = Path(__file__).resolve().parent / "frases.txt"
EXAMEN = RAIZ / "voz_bmo" / "examen_frases.txt"
MIN_PALABRAS, MAX_PALABRAS = 3, 20

HORAS = ["una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce"]
MINUTOS = ["", " y cinco", " y diez", " y cuarto", " y veinte", " y media", " y cuarenta", " menos cuarto",
           " menos diez", " en punto"]
PARTES = ["de la mañana", "de la tarde", "de la noche", "del mediodía"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
CANTIDADES = ["cinco", "diez", "quince", "veinte", "treinta", "cuarenta y cinco", "dos", "tres"]
TAREAS = ["tomar agua", "sacar la basura", "llamar a mamá", "estudiar para el examen", "comprar leche",
          "pagar el internet", "lavar los platos", "darle comida al perro", "revisar el correo",
          "ir al banco", "hacer ejercicio", "apagar la estufa", "regar las plantas", "entregar la tarea",
          "tomarte la medicina", "cargar el celular", "recoger la ropa", "llamar al doctor",
          "comprar el regalo", "cancelar la cita", "mandar el informe", "cortar el pasto",
          "limpiar el cuarto", "ver el partido", "descansar los ojos", "estirar la espalda"]
APPS = ["YouTube", "Spotify", "Discord", "Google", "WhatsApp", "Netflix", "Telegram", "Firefox",
        "Chrome", "Steam", "Twitch", "Instagram", "TikTok", "Gmail", "Facebook", "Twitter",
        "Visual Studio Code", "Minecraft", "Wikipedia", "Amazon", "Prime Video", "Disney Plus"]
COSAS = ["el clima", "las noticias", "una receta de pasta", "los resultados del partido", "un chiste",
         "el precio del dólar", "la capital de Francia", "cómo hacer pan", "videos de gatos",
         "música para estudiar", "la película de esta noche", "el horario del cine", "un tutorial de guitarra",
         "la traducción de esa palabra", "datos curiosos del espacio", "la letra de la canción"]
CANCIONES = ["música tranquila", "rock clásico", "salsa", "reguetón", "música de los ochenta", "jazz",
             "la lista de favoritos", "algo para bailar", "música para dormir", "canciones de videojuegos"]
CIUDADES = ["Cali", "Bogotá", "Medellín", "Ciudad de México", "Madrid", "Buenos Aires", "Lima", "Santiago"]
CLIMA = ["soleado", "nublado", "lluvioso", "con viento", "fresco", "caluroso"]
GRADOS = ["dieciocho", "veinte", "veintidós", "veinticinco", "veintiocho", "treinta", "quince", "doce"]
NOMBRES = ["Finn", "Jake", "Marceline", "Dulce Princesa", "Rey Helado", "Ricardio", "Gunter",
           "Fionna", "Cake", "Lady Arcoíris"]
EXCLAMACIONES = ["¡Claro que sí!", "¡Qué divertido!", "¡Ay, no!", "¡Genial!", "¡Perfecto!", "¡Uy, perdón!",
                 "¡Con mucho gusto!", "¡Eso fue fácil!", "¡Vamos a jugar!", "¡Qué buena idea!",
                 "¡Oh, qué interesante!", "¡Ya está listo!", "¡Bien hecho, amigo!", "¡Eso es increíble!"]

PLANTILLAS = [
    # horas y fechas
    "Son las {h}{m} {p}.", "Ya son las {h}{m} {p}.", "Es la una{m} {p}.", "Te despierto a las {h}{m} {p}.",
    "Hoy es {d}.", "Mañana es {d}, no lo olvides.", "Hoy es {d} {n} de {mes}.", "El {d} tienes que {t}.",
    "Faltan {c} minutos para las {h}.", "Te aviso a las {h}{m} {p} para {t}.",
    # recordatorios
    "Listo, te recuerdo {t} en {c} minutos.", "Te recuerdo mañana a las {h} {p} que debes {t}.",
    "No olvides {t}.", "Oye, ya es hora de {t}.", "Hace {c} minutos te tocaba {t}.",
    "Cuando vuelvas te recuerdo {t}.", "Guardé el recordatorio para {t} el {d}.",
    "Tienes que {t} antes de las {h} {p}.", "Borré el recordatorio de {t}.",
    "La próxima vez que abras {app} te recuerdo {t}.", "Mañana a primera hora tienes que {t}.",
    # apps
    "Abriendo {app}.", "Ya abrí {app}.", "Abriendo {app} en la tele.", "No encontré {app} en tu computador.",
    "Voy a buscar eso en {app}.", "Te pongo {mus} en {app}.", "Pongo {mus} en la tele.",
    "Cerré {app}.", "¿Quieres que abra {app}?", "{app} ya está abierto.", "Busqué en {app} y esto encontré.",
    # búsquedas y respuestas
    "Déjame buscar {cosa}.", "Encontré {cosa}.", "No encontré nada sobre {cosa}.",
    "Según las noticias de hoy, {cosa} es lo más buscado.", "¿Quieres que te busque {cosa}?",
    "En {ciudad} hoy está {cl}, con {g} grados.", "Mañana en {ciudad} va a estar {cl}.",
    "La temperatura en {ciudad} es de {g} grados.", "Va a hacer {g} grados y estará {cl} en {ciudad}.",
    # charla de BMO
    "Hola {nom}, ¿quieres jugar conmigo?", "{nom}, ¿me ayudas a {t}?", "¡Hola {nom}! Soy Bimo.",
    "{exc} Ya puedes {t}.", "{exc}", "{exc} {nom}, eres mi mejor amigo.",
    "¿Qué quieres hacer ahora, {nom}?", "Yo soy Bimo, tu consola favorita.",
]


def _rellenos(rng):
    return {"h": rng.choice(HORAS[1:]), "m": rng.choice(MINUTOS), "p": rng.choice(PARTES),
            "d": rng.choice(DIAS), "n": rng.choice(HORAS + ["quince", "veinte", "treinta"]),
            "mes": rng.choice(MESES), "c": rng.choice(CANTIDADES), "t": rng.choice(TAREAS),
            "app": rng.choice(APPS), "mus": rng.choice(CANCIONES), "cosa": rng.choice(COSAS),
            "ciudad": rng.choice(CIUDADES), "cl": rng.choice(CLIMA), "g": rng.choice(GRADOS),
            "nom": rng.choice(NOMBRES), "exc": rng.choice(EXCLAMACIONES)}


def _normalizar(frase):
    frase = numeros_a_palabras(re.sub(r"\s+", " ", frase).strip())
    return frase[0].upper() + frase[1:] if frase and frase[0].islower() else frase


def _valida(frase):
    n = len(re.findall(r"\w+", frase))
    return MIN_PALABRAS <= n <= MAX_PALABRAS and not any(c.isdigit() for c in frase)


def frases_ollama(n, modelo=None, timeout=60):
    """Frases cortas «de BMO» generadas por Ollama; [] si no responde."""
    try:
        import requests
        if modelo is None:
            modelo = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))["text_model"]
        prompt = (f"Escribe {n} frases cortas y distintas, en español latino, que diría BMO de Hora de "
                  "Aventura como asistente de casa: saludos, bromas, respuestas cortas, preguntas. Una por "
                  "línea, sin números ni viñetas, sin comillas.")
        r = requests.post("http://127.0.0.1:11434/api/generate", timeout=timeout,
                          json={"model": modelo, "prompt": prompt, "stream": False, "think": False})
        texto = r.json().get("response", "")
    except Exception:
        return []
    return [re.sub(r"^[\s\-\*\d\.\)]+", "", l).strip().strip('"«»') for l in texto.splitlines() if l.strip()]


def armar(n, semilla=7, con_ollama=False):
    """Hasta `n` frases distintas, sin cifras, de 3–20 palabras y fuera del examen."""
    examen = set(EXAMEN.read_text(encoding="utf-8").splitlines()) if EXAMEN.exists() else set()
    rng = random.Random(semilla)
    vistas, fuera = set(), set(examen)
    extra = frases_ollama(min(n // 5, 200)) if con_ollama else []
    for frase in itertools.chain(extra, (p.format(**_rellenos(rng)) for p in
                                         itertools.islice(itertools.cycle(PLANTILLAS), n * 40))):
        frase = _normalizar(frase)
        if frase in fuera or frase in vistas or not _valida(frase):
            continue
        vistas.add(frase)
        if len(vistas) >= n:
            break
    orden = sorted(vistas)
    rng.shuffle(orden)
    return orden


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    fs = armar(n, con_ollama=True)
    SALIDA.write_text("\n".join(fs) + "\n", encoding="utf-8")
    print(f"{len(fs)} frases -> {SALIDA}")


if __name__ == "__main__":
    main()
