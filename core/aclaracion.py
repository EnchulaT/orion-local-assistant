"""F14: ¿se ejecuta, se pregunta o se calla? La decisión previa a cualquier efecto.

`decidir(texto, hay_referente)` junta las piezas de la Fase F: la clase (F01), la polaridad por cláusula
(F05), los pronombres sin referente (F03) y el plan (F08). Devuelve una de:
- «ejecutar»  la orden es clara, afirmada y completa;
- «aclarar»   falta algo (a qué se refiere, qué duración, a quién) y se devuelve la pregunta;
- «abstener»  una cita, un ejemplo, una negación o una orden que no es para el asistente: no se hace nada
              ni se contesta con un efecto;
- «responder» es una consulta (solo lectura) o conversación.
Nunca ejecuta: devuelve la decisión y, si hay que ejecutar, el plan.
"""
import re
from dataclasses import dataclass

from core.comprension import acciones_permitidas, clasificar, plegar, polaridad
from core.planes import Plan, planear

_PRONOMBRE_SUELTO = re.compile(
    r"^(?:(?:me|te|se)\s+)?(?:lo|la|los|las|eso|esto|aquello|ese|esa|esos|esas|este|esta|el otro|la otra)$")
_CON_PRONOMBRE = re.compile(r"\b(?:\w+(?:selo|sela|melo|mela|telo|tela)|(?:pon|abre|cambia|cierra|apaga|enciende|prende|"
                            r"sube|baja|manda|envia|borra|quita|revisa|haz|hazlo|ponlo|cambialo|abrelo|cierralo|apagalo|"
                            r"prendelo|borralo|quitalo|revisalo|mandalo|enviala|ponla)(?:lo|la|los|las)?)\s+"
                            # «prende la tele»: «la» es artículo si le sigue un sustantivo; solo es pronombre al final
                            r"(?:(?:me|te|se)\s+)?(?:eso|esto|aquello|(?:lo|la|los|las)(?!\s+\w)|lo\s+de\s+\w+(?:\s+\w+)*)\b")
_CITA = re.compile(r"[«“\"].+?[»”\"]")
_PIDE_CON_PRONOMBRE = re.compile(r"^(?:me\s+lo\s+(?:pones|pone|abres|abre|cambias|mandas|haces)|lo\s+(?:abro|pongo|cambio|mando|hago|apago)|"
                                 r"hazlo|hazla|cambialo|cambiala|ponlo|ponla|abrelo|abrela|cierralo|cierrala|apagalo|prendelo|borralo|quitalo|pon eso|haz eso|revisa lo\b.*)\b")
_VAGO = re.compile(r"\b(?:lo del otro dia|lo de ayer|lo de antes|lo de siempre|lo que te dije|eso de|lo anterior|lo mismo)\b")
_FALTAN = (
    ("¿Por cuánto tiempo?", re.compile(r"^(?:ponme\s+|pon\s+|crea\s+|activa\s+)?(?:un\s+)?(?:temporizador|cronometro|alarma)\W*$")),
    ("¿Qué quieres que te recuerde, y cuándo?", re.compile(r"^(?:recuerdame|recuerda|recordame|avisame)\W*$")),
    ("¿A quién y qué le digo?", re.compile(r"^(?:mandale|escribele|envia|manda|llama|llamale|dile|dile a)\W*(?:un\s+)?(?:mensaje|whatsapp)?\W*$")),
    ("¿Qué abro?", re.compile(r"^(?:abre|abrir|abreme|ponme|pon|busca|buscame)\W*$")),
    ("¿Qué subo o bajo, y cuánto?", re.compile(r"^(?:sube|baja|cambia)\W*$")),
)


def _ES_PASO(clausula):
    """Una cláusula entra al plan si está afirmada y pide algo (orden, encargo o consulta), no si solo charla."""
    clase, motivo = clasificar(clausula)
    if polaridad(clausula) != "afirmada":
        return False
    # Una charla reconocible (saludo, ánimo) no es un paso; algo que no se entiende SÍ lo es, para preguntarlo.
    return clase != "conversacion" or motivo == "sin verbo de mando ni pregunta"


@dataclass
class Decision:
    accion: str                  # ejecutar | aclarar | abstener | responder
    motivo: str
    pregunta: str = ""
    plan: Plan | None = None


def _sin_vocativo(t):
    return re.sub(r"^(?:(?:oye|hey|ey|bmo|orion|oriel|ori)\s+)+", "", plegar(t)).strip(" ¿?")


def decidir(texto, hay_referente=False, resolver=None):
    """`hay_referente`: ¿se acaba de hablar de algo a lo que «eso/lo» pueda apuntar? (F02/F03)."""
    clase, _ = clasificar(texto)
    permitidas, bloqueadas = acciones_permitidas(texto)
    if not permitidas:
        negadas = [m for _, m in bloqueadas if m in ("negada", "mencion")]
        if negadas:
            return Decision("abstener", "negada o mencionada: " + negadas[0])
        if _CITA.search(texto):
            return Decision("abstener", "cita de otra persona o de una obra")
    plano = _sin_vocativo(texto)
    pide_algo = clase in ("orden", "encargo") or bool(permitidas) or _PIDE_CON_PRONOMBRE.match(plano)
    if pide_algo:
        for pregunta, rx in _FALTAN:
            if rx.match(plano):
                return Decision("aclarar", "falta un dato esencial", pregunta)
        if not hay_referente and (_CON_PRONOMBRE.search(plano) or _VAGO.search(plano) or _PIDE_CON_PRONOMBRE.match(plano)
                                  or re.match(r"^(?:\w+)\s+(?:eso|esto)$", plano)):
            return Decision("aclarar", "pronombre sin referente", "¿A qué te refieres?")
    if not permitidas:
        if clase == "consulta":
            return Decision("responder", "consulta de solo lectura")
        if clase in ("orden", "encargo"):
            return Decision("aclarar", "no estoy seguro de qué pedir", "¿Me lo dices de otra forma?")
        return Decision("responder", "conversación")
    if permitidas or clase in ("orden", "encargo", "consulta"):
        plan = planear(texto, resolver, permitir=_ES_PASO)
        if plan.sin_resolver:
            return Decision("aclarar", "no entendí parte de la orden",
                            "No entendí «" + plan.sin_resolver[0] + "». ¿Qué quieres que haga?", plan)
        if plan.pasos:
            return Decision("ejecutar", "orden clara", plan=plan)
    if clase == "consulta":
        return Decision("responder", "consulta de solo lectura")
    return Decision("aclarar", "no estoy seguro de qué pedir", "¿Me lo dices de otra forma?")
