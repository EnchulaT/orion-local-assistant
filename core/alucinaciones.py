"""Frases que whisper inventa con audio casi vacío (entrenado con YouTube) y que BMO no debe
tratar como algo que dijo el usuario. Una sola lista para todo el proyecto."""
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
    # Un bucle de whisper repite lo mismo seguido («qué qué qué», «y no sé y no sé y no sé») o una
    # palabra llena medio texto. En habla real también se repiten palabras: «estoy» ×3 en 20 palabras,
    # o las autocorrecciones («apaga el modo transcripción, el modo… perdón, el modo hablar»: «modo» ×3
    # en 7 palabras, que con el umbral viejo de un tercio se tiraba como basura).
    palabras = [p for p in plano.split() if p not in REPETIBLES]
    return _repite_seguido(palabras) or any(
        palabras.count(p) >= 3 and 2 * palabras.count(p) >= len(palabras) for p in set(palabras))


def _repite_seguido(palabras, veces=3):
    """¿Algún trozo de 2 a 4 palabras se repite `veces` veces seguidas? Una sola palabra no cuenta aquí
    («podrías ver qué, qué, qué proceso…» es tartamudeo normal, 12-dic): eso lo cubre la regla de la
    palabra que es la mitad del texto."""
    for n in range(2, 5):
        for i in range(len(palabras) - n * veces + 1):
            trozo = palabras[i:i + n]
            if all(palabras[i + k * n:i + (k + 1) * n] == trozo for k in range(1, veces)):
                return True
    return False


# Respaldo: Nemotron no oyó nada y whisper devolvió algo. En los logs reales casi siempre fue ruido
# (TV, nadie habló) y whisper inventó su frase típica («¿Cuáles son las que se han hecho?» ×12 y
# variantes) o una palabra suelta que es el resto del «bimo» («Motivo», «Postimo»).
INICIOS_RESPALDO = ("cuales son", "cual es el video")
# Respuestas de una palabra que sí se dicen (a una pregunta de BMO, o para saludar/parar).
UNA_PALABRA_VALIDA = {"hola", "no", "si", "ok", "vale", "listo", "dale", "para", "basta", "alto", "chao"}


def es_alucinacion_de_respaldo(texto):
    """Más estricto que `es_alucinacion`: solo para el texto de whisper cuando Nemotron no oyó nada."""
    plano = normalizar(texto)
    if es_alucinacion(texto) or plano.startswith(INICIOS_RESPALDO):
        return True
    palabras = plano.split()
    return len(palabras) == 1 and palabras[0] not in UNA_PALABRA_VALIDA


# Respuestas cortas válidas pese a tener menos de 3 letras.
CORTAS_VALIDAS = {"si", "no", "ok"}


def es_basura(texto):
    """Transcripción que no debe llegar al LLM: vacía, una marca de no-voz de whisper ([Música],
    [BLANK_AUDIO], (risas)), una alucinación conocida o menos de 3 letras (salvo «sí», «no», «ok»).
    Los modelos chicos responden a la basura repitiendo instrucciones en vez de pedir aclaración."""
    limpio = texto.strip()
    if not limpio or re.fullmatch(r"[\[\(].*[\]\)]?", limpio) or es_alucinacion(limpio):
        return True
    letras = re.sub(r"[^\w]", "", limpio)
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", letras.lower()) if not unicodedata.combining(c))
    return sin_tildes not in CORTAS_VALIDAS and len(letras) < 3
