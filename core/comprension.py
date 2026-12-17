"""Comprensión de lo que se dijo, sin ejecutar nada (Fase F).

F01 `clasificar`: conversación | consulta | orden | encargo, con reglas determinísticas sobre el texto
transcrito. Es la compuerta previa a las herramientas: solo una «orden» (o un «encargo») puede terminar en
un efecto; una consulta lee, la conversación solo habla. Las confusiones se miden con
`benchmarks/evaluar_intenciones.py` sobre `benchmarks/corpus/intenciones.json`.
"""
import re
import unicodedata

CLASES = ("conversacion", "consulta", "orden", "encargo")


def plegar(texto):
    sin = "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9ñ?¿ ]", " ", sin.replace("ñ", "n")).split())


_VOCATIVO = re.compile(r"^(?:(?:oye|hey|ey|bmo|orion|oriel|ori|vimo|bimo)\s+)+")
_CORTESIA = re.compile(r"^(?:(?:por favor|porfa|porfis|ya|entonces|pues|bueno|y|ahora|tambien)\s+)+")

# Verbos de mando (imperativo tú, con o sin pronombre pegado: «ponme», «apágalo»).
_IMPERATIVOS = (r"pon|poner|prende|prender|enciende|encender|apaga|apagar|abre|abrir|cierra|cerrar|baja|bajar|sube|subir|"
                r"pausa|pausar|reanuda|continua|sigue|cambia|cambiar|ve|ir|vete|manda|mandar|envia|enviar|silencia|silenciar|"
                r"reproduce|reproducir|toca|tocar|llama|llamar|mueve|mover|recuerdame|recuerda|agenda|agendame|programa|"
                r"anota|apunta|crea|agrega|agregar|anade|quita|quitar|borra|borrar|elimina|eliminar|reinicia|reiniciar|"
                r"suspende|suspender|activa|activar|desactiva|desactivar|inicia|iniciar|lanza|ejecuta|ejecutar|pasa|"
                r"minimiza|maximiza|despiertame|levantame|ponme|dejame|pasame|salta|adelanta|retrocede|repite|para|detente|"
                r"cancela|cancelar|posponme|pospon|aplaza|reprograma|marca|completa|guarda|guardar|captura|toma|enfoca|"
                r"escribe|escribele|escribeme|escondete|aparece|muestrate|olvida|olvidalo|avisame|muevete|apagalo|prendelo|abrelo|cierralo|subele|bajale|ponle|ponlo|ponla|quitalo|borralo")
_PRONOMBRES = r"(?:me|te|lo|la|los|las|le|les|nos|se|selo|sela)*"
_YA_HECHO = re.compile(r"^ya (?:lo |la |los |las )?(?:hice|hizo|termine|acabe|compre|llame|pague|envie|mande|lei|resolvi)\b")
_ORDEN_RE = re.compile(rf"^(?:{_IMPERATIVOS}){_PRONOMBRES}\b")
_PEDIDO_CORTES = re.compile(
    r"^(?:me\s+)?(?:puedes|podrias|podes|quieres|serias capaz de|me haces el favor de|me haces un favor y|haces el favor de|"
    r"harias el favor de|te puedo pedir que|sera que puedes)\s+(?:por favor\s+)?(?P<resto>.+)$")
_INFINITIVO_INFO = re.compile(r"^(?:decir|contar|explicar|ensenar|mostrar|saber|informar|ayudar|responder|decirme|contarme|"
                              r"explicarme|ensenarme|mostrarme|ayudarme|responderme|buscar|buscarme|investigar|averiguar|traducir|calcular|leer|consultar)")

_ENCARGO = re.compile(
    r"\b(?:encargate|encargarte|encargo|en segundo plano|cuando termines|cuando acabes|cuando puedas y me|"
    r"me avisas|me avisas cuando|avisame cuando|avisame si|avisame de|me cuentas despues|me dices despues|"
    r"me dices luego|me cuentas luego|mantenme al tanto|vigila|vigilame|estate pendiente)\b"
    r"|\b(?:y|luego|despues)\s+(?:me\s+)?(?:avisas|cuentas|dices|informas|comentas)\b")

_SALUDOS = re.compile(
    r"^(?:hola|buenas|buenos dias|buenas tardes|buenas noches|que tal|como estas|como te va|como andas|como amaneciste|"
    r"que hubo|quiubo|que mas|que haces|que cuentas|gracias|muchas gracias|mil gracias|de nada|perdon|disculpa|chao|adios|"
    r"hasta luego|nos vemos|buen dia|genial|perfecto|listo|vale|ok|okay|esta bien|claro|exacto|jaja+|bien|mal|aja|ya veo|"
    r"que bien|que mal|que pena|que miedo|que susto|que cansancio|que dia|que lindo|que rico|que pereza)\b")
_OPINION = re.compile(
    r"^(?:tu que opinas|que opinas|que piensas|que crees|tu que crees|tu que piensas|opinas|piensas que|crees que|te parece|"
    r"cuentame un chiste|dime un chiste|un chiste|cantame|dime algo|hablame|platicame|charlemos|hablemos|"
    r"te quiero|eres|me caes|me gustas|me siento|estoy (?:cansad|triste|content|aburrid|enojad|feliz|nervios|estresad)|"
    r"tengo (?:sueno|hambre|miedo|frio|calor|pereza|ganas|ansiedad)|me duele|me aburro|extrano|me parece|"
    r"yo creo|yo pienso|a mi me|mi dia|hoy fue|hoy me|ayer me|ayer fue|es que|lo que pasa)\b")
_INTERROGATIVO = re.compile(
    r"^¿?\s*(?:que|cual|cuales|cuanto|cuanta|cuantos|cuantas|quien|quienes|donde|adonde|cuando|como|por que|porque|para que|"
    r"hay|habra|sera|esta|estan|es|son|fue|fueron|tengo|tienes|tiene|tenemos|queda|quedan|cuesta|vale|sabes|conoces|"
    r"recuerdas|puedo|se puede|existe|dime|decime|cuentame|explicame|ensename|muestrame|dame|informame|averigua|busca|"
    r"buscame|investiga|consulta|revisa|mira|fijate|lee|leeme|traduce|traduceme|calcula|calculame|convierte|define)\b")
_ASISTENTE = re.compile(r"^(?:¿?\s*)?(?:como estas|como te llamas|quien eres|que eres|que puedes hacer|que sabes hacer|como te va|"
                        r"estas ahi|me escuchas|me oyes|estas despierto|sigues ahi)\b")


def _limpiar(texto):
    t = plegar(texto)
    t = _VOCATIVO.sub("", t)
    t = _CORTESIA.sub("", t)
    return t.strip(" ¿?")


def clasificar(texto):
    """→ (clase, motivo). Nunca ejecuta nada ni consulta herramientas; solo lee el texto."""
    original = plegar(texto)
    t = _limpiar(texto)
    if not t:
        return "conversacion", "vacio"
    if _ENCARGO.search(t):
        return "encargo", "delega o pide aviso diferido"
    if _ASISTENTE.match(t) or _SALUDOS.match(t):
        return "conversacion", "saludo o trato con el asistente"
    m = _PEDIDO_CORTES.match(_VOCATIVO.sub("", original).strip(" ¿?"))
    if m:
        if _INFINITIVO_INFO.match(m["resto"]) or _INTERROGATIVO.match(m["resto"]):
            return "consulta", "pide información con cortesía"
        return "orden", "pedido cortés de una acción"
    if re.match(r"^(?:sigue|continua|queda|pasa)\s+\w+(?:ando|iendo)\b", t):
        return "consulta", "pregunta por un estado en curso («¿sigue lloviendo?»)"
    if _YA_HECHO.match(_VOCATIVO.sub("", original)):
        return "orden", "da por hecho un pendiente (cambia su estado)"
    if _ORDEN_RE.match(t):
        if re.match(r"^(?:busca|buscame|investiga|averigua|consulta|revisa|mira|fijate|lee|leeme|traduce|traduceme|calcula|"
                    r"calculame|convierte|define|dime|decime|cuentame|explicame|ensename|muestrame|dame|informame)\b", t):
            return "consulta", "pide información"
        return "orden", "verbo de mando"
    if _OPINION.match(t):
        return "conversacion", "opinión, ánimo o charla"
    if _INTERROGATIVO.match(t) or "?" in texto or "¿" in texto:
        return "consulta", "pregunta"
    return "conversacion", "sin verbo de mando ni pregunta"
