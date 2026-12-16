"""Métricas para comparar transcripciones."""
import re
import unicodedata


def _normalizar(texto):
    """Minúsculas, sin tildes, sin puntuación y con espacios colapsados."""
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^\w\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def errores_palabras(ref, hyp):
    """Distancia de Levenshtein y cantidad de palabras de referencia para el WER de corpus."""
    r = _normalizar(ref).split()
    h = _normalizar(hyp).split()
    previa = list(range(len(h) + 1))
    for i, pr in enumerate(r, start=1):
        actual = [i] + [0] * len(h)
        for j, ph in enumerate(h, start=1):
            actual[j] = min(previa[j] + 1, actual[j - 1] + 1, previa[j - 1] + (pr != ph))
        previa = actual
    return previa[-1], len(r)


def calcular_wer(ref, hyp):
    errores, palabras = errores_palabras(ref, hyp)
    return errores / palabras if palabras else float(bool(errores))
