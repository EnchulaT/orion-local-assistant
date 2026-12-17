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
_CORTESIA = re.compile(r"^(?:(?:por favor|porfa|porfis|ya|entonces|pues|bueno|y|ahora|tambien|mejor)\s+)+")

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
    if re.match(r"^(?:no\s+me\s+(?:hables|molestes|interrumpas|avises)\b|ya\s+(?:me\s+)?puedes\s+(?:hablar|avisarme)\b"
                r"|(?:confirma|confirmar|rechaza|rechazar)\s+(?:la|esa)\s+rutina\b|esa\s+rutina\s+no\b)", t):
        return "orden", "orden de sesión (silencio, rutinas)"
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


# ---- F02: contexto de última intención ------------------------------------------------------------------
import time

_TEMAS = {
    "clima": r"\b(?:clima|lluvia|llover|llueve|lloviendo|temperatura|calor|frio|pronostico|tiempo hara|sol)\b",
    "agenda": r"\b(?:agenda|pendientes?|recordatorios?|tareas?|citas?|reuniones?|compromisos?)\b",
    "hora": r"\b(?:que hora|la hora|hora es)\b",
    "musica": r"\b(?:musica|cancion|canciones|spotify|playlist|disco de|artista)\b",
    "tele": r"\b(?:tele|tv|televisor|televisión|television|netflix|youtube)\b",
    "noticias": r"\b(?:noticias?|titulares|que paso)\b",
    "volumen": r"\b(?:volumen|sonido|audio)\b",
    "recursos": r"\b(?:ram|memoria|disco|cpu|procesador|bateria|red|wifi)\b",
}
_CUANDO = re.compile(r"\b(?:hoy|manana|pasado manana|esta noche|esta tarde|esta manana|ayer|anoche|el lunes|el martes|"
                     r"el miercoles|el jueves|el viernes|el sabado|el domingo|este fin de semana|la proxima semana|"
                     r"la semana que viene|esta semana|ahorita|ahora)\b")
_LUGAR = re.compile(r"\ben\s+(?!la\s|el\s|los\s|las\s|un\s|una\s|mi\s|tu\s|casa\b|serio\b)([a-z]+(?:\s+[a-z]+)?)\s*$")
_SEGUIMIENTO = re.compile(r"^(?:y|pero|entonces|y entonces)\s+(?P<resto>.+)$")


def tema_de(texto):
    t = plegar(texto)
    for tema, patron in _TEMAS.items():
        if re.search(patron, t):
            return tema
    return None


def entidades_de(texto):
    t = plegar(texto).strip(" ?¿")
    e = {}
    m = _CUANDO.search(t)
    if m:
        e["cuando"] = m.group(0)
        t = (t[:m.start()] + " " + t[m.end():]).strip()            # «en Cali hoy» → «en Cali»
    m = _LUGAR.search(t)
    if m:
        e["lugar"] = m.group(1)
    return e


class ContextoIntencion:
    """La última intención de la sesión: clase, tema y entidades. Un seguimiento («¿Y mañana?») hereda el
    tema y cambia solo la entidad dicha; un tema nuevo o el paso de `ttl_s` lo reemplaza. Vive en memoria:
    reiniciar el agente lo vacía (alcance de sesión, sin disco)."""
    def __init__(self, ttl_s=300.0, reloj=time.monotonic):
        self.ttl_s, self._reloj = float(ttl_s), reloj
        self._actual = None
        self._desde = 0.0

    @property
    def actual(self):
        if self._actual and self._reloj() - self._desde > self.ttl_s:
            self._actual = None
        return self._actual

    def olvidar(self):
        self._actual = None

    def interpretar(self, texto):
        """→ {clase, tema, entidades, seguimiento, motivo}. Actualiza el contexto."""
        clase, motivo = clasificar(texto)
        previo = self.actual
        ent = entidades_de(texto)
        t = plegar(texto)
        m = _SEGUIMIENTO.match(re.sub(r"^(?:oye|orion|bmo)\s+", "", t.strip(" ¿?")))
        tema_propio = tema_de(texto)
        if previo and m and not tema_propio and ent:
            # «¿Y mañana?»: mismo tema y clase que antes, con la entidad nueva sobre las anteriores.
            res = {"clase": previo["clase"], "tema": previo["tema"], "entidades": {**previo["entidades"], **ent},
                   "seguimiento": True, "motivo": "seguimiento de la intención anterior"}
        else:
            res = {"clase": clase, "tema": tema_propio, "entidades": ent, "seguimiento": False, "motivo": motivo}
            if previo and tema_propio is None and not ent and clase == "conversacion":
                res["tema"] = None
        self._actual, self._desde = {k: res[k] for k in ("clase", "tema", "entidades")}, self._reloj()
        return res


# ---- F03: resolver referencias sobre una lista ordenada ------------------------------------------------------
from dataclasses import dataclass

_ORDINALES = {"primer": 1, "segund": 2, "tercer": 3, "cuart": 4, "quint": 5, "sext": 6, "septim": 7, "octav": 8,
              "noven": 9, "decim": 10}
_REF_ORDINAL = re.compile(r"\b(?:el|la|lo|al|del|de la)?\s*(" + "|".join(_ORDINALES) + r")(?:o|a|os|as)?\b")
_REF_NUMERO = re.compile(r"\b(?:el|la)?\s*(?:numero|n|opcion|resultado)\s*(\d{1,2})\b|\b(?:el|la)\s+(\d{1,2})\b")
_REF_ULTIMO = re.compile(r"\b(?:el|la|lo)\s+(ultimo|ultima|penultimo|penultima)\b")
_REF_DEICTICO = re.compile(r"\b(?:ese|esa|eso|este|esta|esto|aquel|aquella|aquello)\b")
_REF_ANTERIOR = re.compile(r"\b(?:lo|el|la)\s+anterior\b|\blo\s+de\s+antes\b")
_REF_SIGUIENTE = re.compile(r"\b(?:lo|el|la)\s+siguiente\b")
_REF_OTRO = re.compile(r"\b(?:el|la|lo)\s+otro\b|\b(?:la)\s+otra\b")


@dataclass
class Referencia:
    estado: str                 # ok | sin_referencia | sin_lista | indice_invalido | ambigua
    indice: int | None = None   # 0-based
    elemento: object = None
    pregunta: str = ""          # qué preguntar al usuario si no se pudo resolver


def resolver_referencia(texto, lista, foco=None):
    """Qué elemento de `lista` (ordenada como el usuario la oyó) señala `texto`. `foco` es el índice (0-based)
    del elemento del que se hablaba. Nunca adivina: un índice fuera de rango o dos referentes plausibles
    devuelven una pregunta en vez de elegir."""
    t = plegar(texto)
    n = len(lista or [])

    def ok(i):
        return Referencia("ok", i, lista[i])

    def fuera(pedido):
        return Referencia("indice_invalido", None, None,
                          f"Solo tengo {n} {'opción' if n == 1 else 'opciones'}; no hay {pedido}.")
    ordinal = _REF_ORDINAL.search(t)
    numero = _REF_NUMERO.search(t)
    ultimo = _REF_ULTIMO.search(t)
    if ordinal or numero or ultimo:
        if not n:
            return Referencia("sin_lista", None, None, "No tengo ninguna lista a la que referirme.")
        if ultimo:
            i = n - 1 if ultimo.group(1).startswith("ultim") else n - 2
            return ok(i) if 0 <= i < n else fuera("penúltimo")
        pos = _ORDINALES[ordinal.group(1)] if ordinal else int(numero.group(1) or numero.group(2))
        return ok(pos - 1) if 1 <= pos <= n else fuera(f"un número {pos}")
    if _REF_ANTERIOR.search(t) or _REF_SIGUIENTE.search(t):
        if not n or foco is None:
            return Referencia("sin_referencia", None, None, "¿A cuál te refieres?")
        i = foco - 1 if _REF_ANTERIOR.search(t) else foco + 1
        return ok(i) if 0 <= i < n else Referencia("indice_invalido", None, None, "No hay nada en esa dirección.")
    if _REF_OTRO.search(t):
        if n == 2 and foco in (0, 1):
            return ok(1 - foco)
        return Referencia("ambigua", None, None, "¿Cuál otro?") if n > 1 else Referencia("sin_referencia", None, None,
                                                                                    "¿A cuál te refieres?")
    if _REF_DEICTICO.search(t):
        if n == 0:
            return Referencia("sin_lista", None, None, "No tengo ninguna lista a la que referirme.")
        if foco is not None and 0 <= foco < n:
            return ok(foco)
        if n == 1:
            return ok(0)
        return Referencia("ambigua", None, None, "¿Cuál de las " + str(n) + " opciones?")
    return Referencia("sin_referencia", None, None, "")


# ---- F04: autocorrecciones («el martes, perdón, el jueves») -----------------------------------------------------
_MARCADOR = re.compile(r"\s*,?\s*\b(?:perd[oó]n|perdona|digo|mejor\s+dicho|quise\s+decir|o\s+sea|no,?\s+no|no,?\s+mejor|"
                       r"mejor|me\s+equivoqu[eé])\b\s*,?\s*", re.IGNORECASE)
_DIAS = r"(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)"
_DATOS = {
    "dia": re.compile(rf"\b(?:(?:el|este|el pr[oó]ximo)\s+)?(?:pasado\s+ma[nñ]ana|ma[nñ]ana|hoy|{_DIAS})\b", re.I),
    "hora": re.compile(r"\b(?:a\s+las?\s+\w+(?:\s+y\s+(?:media|cuarto|\w+))?(?:\s+(?:de\s+la\s+(?:ma[nñ]ana|tarde|noche)|"
                       r"am|pm))?|al\s+mediod[ií]a|a\s+medianoche|en\s+\w+\s+(?:minutos?|horas?))\b", re.I),
    "cantidad": re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:minutos?|horas?|grados|por\s*ciento|%|pesos|d[oó]lares)\b", re.I),
}


@dataclass
class Autocorreccion:
    texto: str                  # la frase ya corregida (igual a la original si no hubo corrección)
    cambios: list               # [(tipo, antes, despues)]
    sin_resolver: list          # correcciones que no se supo aplicar (se pregunta, no se adivina)


def _quitar_relleno(t):
    return re.sub(r"\s+", " ", re.sub(r"\s+,", ",", t)).strip(" ,")


def corregir(texto):
    """Aplica las autocorrecciones del habla sustituyendo SOLO el dato corregido (día, hora, cantidad) y
    conservando lo demás. Una corrección de un dato que no aparece antes no se aplica a ciegas."""
    partes = _MARCADOR.split(texto)
    if len(partes) < 2:
        return Autocorreccion(texto, [], [])
    base, cambios, sin = partes[0], [], []
    for trozo in partes[1:]:
        primera, coma, resto = trozo.partition(",")
        aplicado = False
        for tipo, rx in _DATOS.items():
            nuevo = rx.search(primera)
            if not nuevo:
                continue
            previos = list(rx.finditer(base))
            if previos:
                viejo = previos[-1]
                cambios.append((tipo, viejo.group(0), nuevo.group(0)))
                base = base[:viejo.start()] + nuevo.group(0) + base[viejo.end():]
                aplicado = True
            else:
                sin.append(primera.strip())
        if not aplicado and primera.strip() and not sin[-1:] == [primera.strip()]:
            sin.append(primera.strip())
        if coma and resto.strip():
            base = base.rstrip() + " " + resto.strip()
    return Autocorreccion(_quitar_relleno(base), cambios, sin)


# ---- F05: acciones mencionadas o negadas ---------------------------------------------------------------------------
_SEPARADOR = re.compile(r"\s*(?:,|;|\bpero\b|\bsino\b|\by\s+luego\b|\by\s+despues\b|\bluego\b|\bdespues\b|\by\b(?=\s+(?:no|nunca|jamas)\b)"
                        r"|\by\b(?=\s+(?:" + _IMPERATIVOS + r")\b))\s*")
_NEGACION = re.compile(rf"\b(?:no|nunca|jamas|tampoco|ni|sin|evita|evite|deja\s+de|deje\s+de|mejor\s+no|ya\s+no)\s+(?:me\s+|te\s+|lo\s+|la\s+|le\s+|se\s+)*"
                       rf"(?:\w+)")
_NO_RESPUESTA = re.compile(r"^no\s*$")
_MENCION_INICIO = re.compile(
    r"^(?:\w+\s+){0,3}?(?:dijo|dice|dijeron|dicen|me\s+dijo|le\s+dije|te\s+dije|le\s+dijo|te\s+dijo|pidio|pide|escribio|decia|"
    r"cuando\s+(?:te\s+)?(?:digo|diga[s]?|pida[s]?|pido)|si\s+(?:te\s+)?(?:digo|diga[s]?|pido|pida[s]?)|por\s+ejemplo|como\s+cuando|"
    r"la\s+(?:frase|palabra|orden|instruccion)|el\s+(?:comando|mensaje|texto|titulo)|la\s+cancion|no\s+se\s+si|no\s+se\s+como|"
    r"se\s+puede|se\s+podria|quisiera\s+saber|me\s+pregunto|si\s+quisiera|si\s+quiero|aprende|ensename)\b")
_SOLO_INTRODUCTOR = re.compile(r"^(?:por ejemplo|como cuando|si te digo|si te pido|cuando te diga|cuando te pida|la frase|el comando|la orden|dijo|dice|le dije|te dije|aprende|ensename)\s*$")
_ENTRE_COMILLAS = re.compile(r"[«“\"'].+?[»”\"']")


def _clausulas(texto):
    """Cláusulas de la frase, sin vocativo ni muletillas; las que quedan vacías se descartan."""
    sin_citas = _ENTRE_COMILLAS.sub(lambda m: " <cita> ", texto)
    out = []
    for c in _SEPARADOR.split(sin_citas):
        limpio = _limpiar(c) if c else ""
        if limpio:
            out.append(limpio)
    return out


def polaridad(clausula):
    """«afirmada», «negada» o «mencion» (cita, ejemplo, pregunta sobre el comando o hipótesis) de UNA cláusula."""
    t = plegar(clausula)
    if "<cita>" in t or "cita" == t.strip():
        return "mencion"
    t = _limpiar(t)
    if re.match(r"^(?:dime\s+)?que\s+(?:dice|hay\s+escrito)\s+(?:en\s+)?(?:la|mi|esta)\s+pantalla\b", t):
        return "afirmada"                                 # «¿qué dice la pantalla?» es la orden de leerla (J15), no una cita
    if _MENCION_INICIO.match(t):
        return "mencion"
    if re.match(r"^(?:(?:por favor|porfa|entonces|pues|bueno|y)\s+)*ya no quiero (?!que\b)", _VOCATIVO.sub("", plegar(clausula))):
        return "afirmada"                                 # «ya no quiero charlar»: es el pedido de parar, no una negación
    if re.match(r"^no\s+me\s+(?:hables|molestes|interrumpas|avises)\b", t):
        return "afirmada"                                 # «no me hables por una hora»: es la orden de silencio (D4)
    m = re.match(r"^(?:no|nunca|jamas|tampoco|ya no|mejor no|evita|deja de)\b", t)
    if m:
        return "negada"
    if re.search(rf"\b(?:no|nunca|jamas)\s+(?:me\s+|te\s+|lo\s+|la\s+|le\s+|los\s+|las\s+|se\s+)*(?:{_IMPERATIVOS})\w*", t) or \
            re.search(r"\b(?:no|nunca|jamas)\s+(?:vayas|pongas|abras|cierres|apagues|prendas|enciendas|borres|envies|mandes|llames|"
                      r"reinicies|suspendas|elimines|quites|subas|bajes|cambies|toques|reproduzcas|silencies)\b", t):
        return "negada"
    return "afirmada"


def hay_cita(texto):
    """¿Hay un fragmento entre comillas? Lo citado nunca es una orden para el asistente."""
    return bool(_ENTRE_COMILLAS.search(texto or ""))


def acciones_permitidas(texto):
    """Las cláusulas de ORDEN afirmadas: lo único que puede ejecutarse. Lo negado o mencionado se descarta
    (pero se devuelve en `bloqueadas` para registrarlo)."""
    permitidas, bloqueadas = [], []
    heredar = False                                   # tras «por ejemplo,» lo que sigue también es mención
    for c in _clausulas(texto):
        p = "mencion" if heredar else polaridad(c)
        heredar = p == "mencion" and bool(_SOLO_INTRODUCTOR.match(c))
        if p == "afirmada" and clasificar(c)[0] in ("orden", "encargo"):
            permitidas.append(c)
        else:
            bloqueadas.append((c, p if p != "afirmada" else clasificar(c)[0]))
    return permitidas, bloqueadas


def ejecutar_seguro(texto, ejecutar):
    """Llama a `ejecutar(cláusula)` solo por cada orden afirmada. → (resultados, bloqueadas)."""
    permitidas, bloqueadas = acciones_permitidas(texto)
    return [ejecutar(c) for c in permitidas], bloqueadas
