"""Métricas del examen de voces: WER que no castiga cifras («9» = «nueve») y puntaje para ordenar voces."""
import re

from benchmarks.metricas import calcular_wer

_UNIDADES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
             "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete",
             "dieciocho", "diecinueve", "veinte", "veintiuno", "veintidós", "veintitrés",
             "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve"]
_DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta",
            9: "noventa"}
_CENTENAS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos",
             6: "seiscientos", 7: "setecientos", 8: "ochocientos", 9: "novecientos"}


def _en_palabras(n):
    """Entero 0–999 en palabras."""
    if n < 30:
        return _UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DECENAS[d] + (f" y {_UNIDADES[u]}" if u else "")
    if n == 100:
        return "cien"
    c, resto = divmod(n, 100)
    return _CENTENAS[c] + (f" {_en_palabras(resto)}" if resto else "")


def numeros_a_palabras(texto):
    """Cambia los enteros de 0 a 999 escritos con cifras por palabras; deja los demás números igual."""
    return re.sub(r"\b\d{1,3}\b", lambda m: _en_palabras(int(m.group())), texto or "")


def wer_examen(referencia, transcrito):
    """WER entre lo que debía decir la voz y lo que entendió whisper (cifras y «BMO» normalizados)."""
    def preparar(t):
        return re.sub(r"\bbmo\b", "bimo", numeros_a_palabras(t), flags=re.IGNORECASE)
    return calcular_wer(preparar(referencia), preparar(transcrito))


def es_frase_corta(texto):
    """Frases de 1–2 palabras («¡Listo!»): whisper alucina con audio tan corto; se miden aparte."""
    return len(re.findall(r"\w+", texto or "")) <= 2


def puntaje(wer_medio, parecido_medio):
    """Más alto = mejor. Un 10 % de WER cuesta lo mismo que 0,05 de parecido."""
    return parecido_medio - 0.5 * wer_medio
