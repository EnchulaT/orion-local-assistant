"""Resultados directos de solo lectura. El contenido externo no se pasa al router ni al LLM."""
from core.google_lectura import leer
from tools.decorator import tool


@tool(descripcion="Read the senders and subjects of up to three unread inbox messages",
      frases=["revisa mi correo", "lee mi correo", "lee mis correos", "revisa mi gmail",
              "tengo correos nuevos", "qué correos tengo sin leer", "hay correos nuevos"])
def consultar_correo():
    return "SAY::" + leer("correo")


@tool(descripcion="Read today's or tomorrow's Google Calendar events",
      patrones=[r"^\W*(?:qu[eé] (?:hay|tengo)|cu[aá]les son mis eventos|revisa|lee)\s+"
                r"(?:(?:en )?(?:mi |el )?(?:google calendar|calendario(?: de google)?))"
                r"(?:\s+(?:para |de )?(?P<dia>hoy|ma[nñ]ana))?\W*$",
                r"^\W*qu[eé] (?:hay|tengo)\s+(?:para )?(?P<dia>hoy|ma[nñ]ana)\s+"
                r"en (?:mi |el )?(?:google calendar|calendario(?: de google)?)\W*$"])
def consultar_calendario(dia: str = "hoy"):
    return "SAY::" + leer("calendario", dia.lower() in ("mañana", "manana"))
