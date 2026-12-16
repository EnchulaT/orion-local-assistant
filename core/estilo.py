"""Filtro de frases antes de decirlas: el modelo de 2B cierra casi todo con una pregunta.

Probado el 2026-12-12 con el system prompt real: aunque el prompt lo prohíbe, Bonsai 2B terminó 6 de
6 respuestas de charla con una pregunta («¿Hay algo que te gustaría hacer hoy?») y a los recordatorios
les agregó «¿Qué necesitas hacer hoy?». Como el prompt no basta, se filtra lo que va al TTS:
  - las ofertas genéricas («¿en qué más te ayudo?», «¿qué necesitas…?») nunca se dicen;
  - como mucho `max_preguntas` preguntas por respuesta (0 en resúmenes y recordatorios);
  - con `sin_relleno`, tampoco las muletillas sueltas del principio («Entiendo.», «¡Vamos!»).
"""
import re

from core.alucinaciones import normalizar

_OFERTA_GENERICA = re.compile(
    r"\b(?:en\s+que\s+(?:mas\s+)?(?:te|le)\s+(?:puedo\s+)?ayud|que\s+necesitas|que\s+piensas|que\s+opinas"
    r"|hay\s+algo|algo\s+(?:mas|que\s+te\s+gustaria|en\s+particular|especifico)|te\s+gustaria"
    r"|quieres\s+que\s+(?:te\s+)?(?:ayude|haga|busque)|puedo\s+ayudarte|necesitas\s+algo|que\s+tal\s+si)\b")
_RELLENO = re.compile(r"^(?:entiendo|claro|vale|listo|vamos|perfecto|bueno|ok|okay|de\s+acuerdo|genial|muy\s+bien"
                      r"|por\s+supuesto|tu\s+puedes)$")


class FiltroFrases:
    def __init__(self, max_preguntas=1, sin_relleno=False):
        self.max_preguntas = max_preguntas
        self.sin_relleno = sin_relleno
        self.preguntas = 0
        self.dichas = 0

    def pasa(self, frase):
        """¿Se dice esta frase? (Lleva la cuenta: llamar una vez por frase, en orden.)"""
        limpia = (frase or "").strip()
        plano = normalizar(limpia)
        if self.sin_relleno and self.dichas == 0 and _RELLENO.match(plano):
            return False
        if limpia.endswith("?"):
            if _OFERTA_GENERICA.search(plano) or self.preguntas >= self.max_preguntas:
                return False
            self.preguntas += 1
        self.dichas += 1
        return True


def tema_aprendizaje(texto):
    """Detecta una intención personal de aprender. No convierte el comentario en una orden."""
    m = re.fullmatch(r"(?:estoy pensando en|quiero|quisiera|me gustar[ií]a|tengo ganas de) "
                     r"aprender ([\w áéíóúñü]{2,70})[.!]?", texto.strip(), re.I)
    if not m or re.search(r"\b(?:pero|aunque|no|sin|luego|después|y)\b", m[1], re.I):
        return None
    return m[1].strip()


def respuesta_oferta(texto):
    """Solo una aceptación explícita activa una sugerencia. Otra orden sigue su propio turno."""
    plano = normalizar(texto)
    if plano in {"no", "no gracias", "ahora no", "dejalo", "cancela", "mejor no"}:
        return "no"
    if re.fullmatch(r"(?:si|dale|claro|de una|hazlo)(?: por favor)?", plano):
        return "si"
    return None


def es_curiosidad(texto):
    return bool(re.fullmatch(
        r"(?:estoy aburrid[ao] )?(?:cuentame algo (?:interesante|curioso)|dime algo interesante|"
        r"cuentame (?:un dato curioso|una curiosidad)|sorprendeme)|estoy aburrid[ao]",
        normalizar(texto)))


def pregunta_personal(texto):
    """Preguntas sobre los gustos de Orión, para responder sin herramientas."""
    return bool(re.match(r"^(?:(?:y )?(?:a )?ti |tu )?(?:que (?:te gusta|harias|opinas|prefieres|"
                         r"es lo que mas te gusta)|te gustan?|cual es tu .* favorit[ao])\b",
                         normalizar(texto)))
