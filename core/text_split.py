"""Corte del texto que va llegando del LLM en fragmentos para el TTS.

El TTS habla oración por oración. Para que el primer audio salga antes, el primer fragmento de
una respuesta también puede cortarse en una cláusula (coma, punto y coma o dos puntos) si ya
tiene suficientes palabras.
"""
import re

_FIN_ORACION = re.compile(r"(?<!\d)(?:[.!?]+(?=\s)|(?<=\n))")
_ABREVIATURA = re.compile(r"(?:\b(?:Sr|Sra|Dr|Dra|Prof|etc|ej|pág|núm|vs)|\d)\.$", re.IGNORECASE)
_FIN_CLAUSULA = re.compile(r"[,;:](?=\s)")  # «3,5» no corta: la coma va seguida de un dígito


def _oraciones_completas(buf):
    """Extrae oraciones completas terminadas en [.!?\\n] seguidos de espacio, sin partir decimales ni abreviaturas."""
    sentences = []
    last_end = 0
    for m in _FIN_ORACION.finditer(buf):
        end = m.end()
        candidate = buf[last_end:end].strip()
        if not candidate:
            continue
        if _ABREVIATURA.search(candidate):
            continue
        sentences.append(candidate)
        last_end = end
    return sentences, buf[last_end:].lstrip()


def dividir_para_tts(buf, primer_fragmento, min_palabras):
    """Devuelve (fragmentos listos para hablar, resto pendiente).

    Primero corta oraciones completas. Si no hay ninguna y es el primer fragmento de la respuesta,
    corta en la primera cláusula cuyo texto previo tenga al menos `min_palabras` palabras.
    """
    oraciones, resto = _oraciones_completas(buf)
    if oraciones or not primer_fragmento or min_palabras <= 0:
        return oraciones, resto
    for m in _FIN_CLAUSULA.finditer(buf):
        previo = buf[:m.end()].strip()
        if len(previo.split()) >= min_palabras:
            return [previo], buf[m.end():].lstrip()
    return [], resto
