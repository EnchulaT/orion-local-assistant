"""Memoria automática: después de responder, en segundo plano, guarda lo que dijiste sobre ti.

Para no gastar tiempo en cada turno:
  1. Un filtro barato (regex, microsegundos) deja pasar solo frases en primera persona con pinta de
     dato duradero («me gusta…», «mi hermana se llama…», «vivo en…», «soy…»). La mayoría de los
     turnos («qué hora es», «prende la tele») ni siquiera llegan al paso 2.
  2. Se guarda tu frase tal cual la dijiste («vivo en Cali»), sin muletillas. Es lo que hace por
     defecto: no cuesta nada y no inventa. Con `memoria_auto_llm` el LLM la reescribe en tercera
     persona («Vive en Cali.»), pero Bonsai 2B lo hace mal («Le vive en Cali», «Su estudia…») e
     inventa («tengo dos gatos» → «Le gustan los gatos»), medido el 2026-12-12; queda para un modelo
     más grande. Corre en un hilo cuando el turno ya terminó de hablar.
Lo pasajero no se guarda: frases con «hoy», «ahora», «estoy», «está»… («mi mamá está enferma hoy»).
"""
import re
import threading

from core import memoria_larga

# Primera persona con algo duradero. Sin «tengo» solo (tengo hambre/sueño/frío).
_DATO_PERSONAL = re.compile(
    r"\b(?:me\s+(?:gusta|gustan|encanta|encantan|interesa|interesan|choca|chocan|molesta|molestan|aburre|llamo|dicen)"
    r"|no\s+me\s+gusta|odio|prefiero|soy\s+(?:de|al[eé]rgic|vegetarian|vegan|intolerante)"
    r"|vivo\s+en|nac[ií]\s+en|trabajo\s+(?:en|como|de)|estudio\s+(?:en|\w+)|mi\s+(?:cumplea[nñ]os|"
    r"hermana|hermano|mam[aá]|pap[aá]|madre|padre|novio|novia|esposo|esposa|pareja|hijo|hija|perro|perra|"
    r"gato|gata|mascota|abuel[oa]|t[ií][oa]|prim[oa]|amig[oa]|mejor\s+amig[oa]|color|comida|canci[oó]n|"
    r"banda|serie|pel[ií]cula|libro|juego|equipo|carrera|trabajo|universidad|casa|apartamento|carro|moto)"
    r"|tengo\s+(?:un|una|dos|tres|\d+)\s+(?:a[nñ]os|hij|herman|perr|gat|mascota|carro|moto))", re.I)

# Respuestas que no son un dato en tercera persona: negativas, preguntas o hablándole a ella.
_NO_ES_DATO = re.compile(r"\?|\b(?:informaci[oó]n|no\s+(?:tengo|hay|se\s+menciona|dijo|s[eé]|puedo|encuentro)|"
                         r"tus?|te|yo|mis?|usted|lo\s+siento)\b", re.I)

PROMPT = (
    "Lee lo que dijo la usuaria. Si cuenta un dato DURADERO sobre ella (gustos, familia, mascotas, "
    "dónde vive o estudia, alergias, fechas importantes), escríbelo en UNA frase corta en tercera "
    "persona, en español, empezando con verbo o sujeto (por ejemplo: «Le gusta el café sin azúcar.», "
    "«Su hermana se llama Ana.»). Si no hay un dato duradero (estados de ánimo, pedidos, preguntas), "
    "responde solo: NADA")


# Lo pasajero: estados y cosas de hoy.
_PASAJERO = re.compile(r"\b(?:hoy|ahora|ahorita|ayer|anoche|todav[ií]a|estoy|est[aá]|estamos|est[aá]n|"
                       r"esta\s+(?:noche|tarde|ma[nñ]ana|semana|canci[oó]n|serie|pel[ií]cula)|"
                       r"este\s+(?:momento|rato|fin)|en\s+este\s+momento)\b", re.I)
# Muletillas y el nombre del asistente al principio o al final.
_RELLENO_INICIO = re.compile(r"^\W*(?:(?:oye|hey|bueno|pues|sabes\s+qu[eé]|bmo|ori[oó]n|oriel|uriel|orien|oriol)\W+)*", re.I)
_RELLENO_FIN = re.compile(r"(?:\W+(?:por\s+fa(?:vor)?|bmo|ori[oó]n|oriel))*\W*$", re.I)


def parece_dato(texto):
    return bool(texto) and bool(_DATO_PERSONAL.search(texto)) and not _PASAJERO.search(texto)


def frase_limpia(texto):
    """Tu frase sin muletillas ni el nombre del asistente: «Oye, vivo en Cali, por favor» → «vivo en Cali»."""
    t = _RELLENO_FIN.sub("", _RELLENO_INICIO.sub("", texto or "")).strip()
    return t if len(t.split()) >= 2 else None


def limpiar_respuesta(respuesta):
    """La frase del LLM lista para guardar, o None si dijo NADA o devolvió algo raro."""
    t = (respuesta or "").strip().strip("«»\"'").strip()
    t = t.splitlines()[0].strip() if t else ""
    if not t or "nada" in t.lower()[:8] or len(t) > 160 or len(t.split()) < 3:
        return None
    if _NO_ES_DATO.search(t):    # «No tengo información…», «¿Qué te gusta?», «Tus gustos…»
        return None
    return t if t.endswith(".") else t + "."


def pedido(texto):
    """El mensaje de usuario de la extracción. Va DESPUÉS del system prompt normal del agente (no con
    uno propio): así comparte el prefijo que llama-server tiene en caché y el siguiente turno no
    tiene que volver a procesar el system prompt."""
    return f"{PROMPT}\n\nLo que dijo: «{texto}»"


def extraer(texto, llamar_llm):
    """`llamar_llm(contenido_del_mensaje_de_usuario) -> str`. Devuelve el dato o None."""
    if not parece_dato(texto):
        return None
    return limpiar_respuesta(llamar_llm(pedido(texto)))


def guardar_en_segundo_plano(texto, llamar_llm=None, ruta=memoria_larga.ARCHIVO):
    """Lanza el hilo (o nada, si el filtro no deja pasar la frase). Devuelve el hilo o None.
    Sin `llamar_llm` se guarda la frase tal cual (frase_limpia)."""
    if not parece_dato(texto):
        return None

    def trabajar():
        try:
            dato = extraer(texto, llamar_llm) if llamar_llm else frase_limpia(texto)
            if dato and memoria_larga.recordar(dato, ruta, origen="auto"):
                print(f"[MEMORIA] Guardado: {dato}", flush=True)
        except Exception as e:      # nunca debe tumbar al agente
            print(f"[MEMORIA] No se pudo guardar ({e}).", flush=True)

    hilo = threading.Thread(target=trabajar, name="memoria-auto", daemon=True)
    hilo.start()
    return hilo
