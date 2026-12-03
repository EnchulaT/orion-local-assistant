"""Frases que whisper inventa con audio casi vacío (entrenado con YouTube) y que BMO no debe
tratar como algo que dijo el usuario. Una sola lista para `agent.py` y `audio/stt_whisper.py`."""
import re
import unicodedata

# Texto completo, sin tildes ni signos.
FRASES_EXACTAS = {
    "suscribete", "suscribete al canal", "suscribanse", "gracias por ver",
    "gracias por ver el video", "like y suscribete", "no olvides suscribirte",
    "gracias", "all right", "thank you", "cuales son", "cuales",
}
# Basta con que el texto empiece o contenga esto.
FRAGMENTOS = ("cuales son las que se han", "subtitulos realizados por", "subtitulado por")
# Palabras que sí se repiten en habla real («no, no, no»).
REPETIBLES = {"no", "si", "ya", "muy", "ok"}


def normalizar(texto):
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto.lower())
                         if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", sin_tildes).split())


def es_alucinacion(texto):
    plano = normalizar(texto)
    if plano in FRASES_EXACTAS or any(f in plano for f in FRAGMENTOS):
        return True
    palabras = [p for p in plano.split() if p not in REPETIBLES]
    return any(palabras.count(p) >= 3 for p in set(palabras))
