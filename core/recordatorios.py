"""Recordatorios: entender «recuérdame que mañana a las 3 tengo cita con el médico» y guardarlos.

Funciones puras (sin audio ni GUI): `interpretar(texto, ahora)` saca qué y cuándo; `describir_cuando`
lo dice en voz alta; `Almacen` los guarda en un JSON (fuera de git: es tu agenda).

Cuándo se entiende:
  - relativo: «en 20 minutos», «en media hora», «en un rato» (30 min), «más tarde» (2 h);
  - día: «hoy», «mañana», «pasado mañana», «el viernes», «el próximo lunes», «el 15 de diciembre»,
    «la próxima semana» (lunes); «esta noche/tarde/mañana»;
  - hora: «a las 3», «a las 3 y media», «a las 7:30 de la noche», «a la una», «al mediodía».
    Sin «de la mañana/am», una hora de 1 a 7 se toma de la tarde (nadie agenda a las 3 a. m.).
  - sin hora pero con día: a las 9 de la mañana de ese día.
Disparadores sin hora: «la próxima vez que abra Spotify», «cuando vuelva», «la próxima vez que
hable contigo». Sin nada de eso, queda como pendiente (sale en el resumen del día y en la lista).
"""
import datetime as dt
import json
import os
import re
import threading
import unicodedata
import uuid

from llm.prompts import PROMPT_RECORDATORIO

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIAS_HABLADOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
_NUMEROS = {
    "una": 1, "un": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
    "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
    "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
    "veinticinco": 25, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "cincuenta": 50,
}
_NUM = r"\d{1,2}|" + "|".join(sorted(_NUMEROS, key=len, reverse=True))
HORA_POR_DEFECTO = 9


def plegar(texto):
    """Minúsculas y sin tildes, conservando la longitud (las posiciones sirven en el original)."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in texto.lower())


def _numero(palabra):
    palabra = palabra.strip()
    return int(palabra) if palabra.isdigit() else _NUMEROS.get(palabra)


# --- Expresiones de tiempo (sobre el texto plegado) ---------------------------------------------
_RELATIVO = re.compile(rf"\ben\s+(?P<n>{_NUM})\s+(?P<u>minutos?|min|horas?|dias?|semanas?)\b")
_RELATIVO_FIJO = re.compile(r"\b(?P<f>en\s+media\s+hora|en\s+un\s+rato|en\s+un\s+ratico|mas\s+tarde"
                            r"|en\s+una\s+hora)\b")
_HORA = re.compile(
    rf"\b(?:a\s+las?|tipo|como\s+a\s+las?)\s+(?P<h>{_NUM})"
    rf"(?:(?::|\s+y\s+)(?P<m>media|cuarto|{_NUM})|\s+menos\s+(?P<menos>cuarto|{_NUM}))?"
    r"(?:\s+(?P<p>de\s+la\s+manana|de\s+la\s+tarde|de\s+la\s+noche|del\s+mediodia|de\s+la\s+madrugada"
    r"|am|pm|a\.\s*m\.?|p\.\s*m\.?))?")
# «de dos a cuatro de la tarde», «desde las 3 hasta las 5»: cuenta la hora de inicio, con el periodo
# del final si el inicio no lo trae.
_RANGO = re.compile(
    rf"\b(?:de|desde)\s+(?:las?\s+)?(?P<h>{_NUM})(?:(?::|\s+y\s+)(?P<m>media|cuarto|{_NUM}))?(?P<menos>(?!))?"
    rf"\s+(?:a|hasta)\s+(?:las?\s+)?(?:{_NUM})(?:(?::|\s+y\s+)(?:media|cuarto|{_NUM}))?"
    r"(?:\s+(?P<p>de\s+la\s+manana|de\s+la\s+tarde|de\s+la\s+noche|am|pm))?")
# Relleno que no es parte de lo que hay que recordar.
_RELLENO = re.compile(r"\b(?:por\s+favor|porfa(?:vor)?|porfis)\b|(?<=recuerdame)\s+tambien\b|^\W*tambien\b")
_MEDIODIA = re.compile(r"\b(?:al|a)\s+(?P<x>mediodia|medianoche)\b")
_FRANJA = re.compile(r"\besta\s+(?P<franja>noche|tarde|manana)\b")
_DIA_RELATIVO = re.compile(r"\b(?P<d>pasado\s+manana|hoy|(?<!de la )manana)\b")
_DIA_SEMANA = re.compile(rf"\b(?:el\s+|este\s+|esta\s+)?(?:(?:el\s+)?proximo\s+)?(?P<dia>{'|'.join(DIAS)})"
                         r"(?:\s+que\s+viene)?\b")
_FECHA = re.compile(rf"\b(?:el\s+)?(?:dia\s+)?(?P<d>{_NUM})\s+de\s+(?P<mes>{'|'.join(MESES)})\b")
_SEMANA = re.compile(r"\b(?:la\s+)?(?:proxima\s+semana|semana\s+que\s+viene)\b")

# --- Disparadores sin hora -----------------------------------------------------------------------
_APP = re.compile(r"\b(?:la\s+)?(?:proxima\s+vez\s+que|cuando)\s+(?:abra|use|entre\s+a|entre\s+en|ponga)\s+"
                  r"(?:el\s+|la\s+)?(?P<app>[a-z0-9]+(?:\s+(?!recuerdame|que\b|y\b|a\b|para\b)[a-z0-9]+){0,2})\b")
_VOLVER = re.compile(r"\bcuando\s+(?:vuelva|regrese|llegue|me\s+siente)(?:\s+(?:al|a\s+la)\s+"
                     r"(?:computador|computadora|pc|compu|escritorio|casa))?\b")
_HABLAR = re.compile(r"\b(?:la\s+)?proxima\s+vez\s+que\s+(?:hable\s+contigo|te\s+hable|hablemos)\b")

# --- Lo que sobra al sacar el «qué» --------------------------------------------------------------
_PEDIDO = re.compile(
    r"^\W*(?:(?:oye|hey|bmo|vimo|bimo)\W+)*(?:por\s+favor\s+)?"
    r"(?:recuerdame|recuerdanos|recuerda|no\s+me\s+dejes\s+olvidar|anota(?:me)?|apunta(?:me)?"
    r"|(?:necesito\s+que\s+)?(?:me\s+)?(?:agrega(?:me|s)?|pon(?:me)?|pongas|crea(?:me|s)?)\s+un\s+recordatorio"
    r"(?:\s+para)?|agrega(?:me)?)"
    r"\W*(?:(?:que|de|a|en\s+mis\s+pendientes)\s+)?")
_PENDIENTES_COLA = re.compile(r"\s*(?:a|en)\s+(?:mis\s+)?(?:pendientes|recordatorios|lista)\s*$")
_SOBRA_INICIO = re.compile(r"^(?:[\W_]|(?:que|de|y|el|para|recuerdame|a)\b)+")
_SOBRA_FIN = re.compile(r"(?:[\W_]|\b(?:que|y|de|el|para|recuerdame|a|las?))+$")


class Recordatorio(dict):
    """Un recordatorio. Es un dict (va tal cual al JSON) con acceso por atributo de solo lectura."""
    __getattr__ = dict.get


def _hora_de(m):
    h = _numero(m["h"])
    if h is None or h > 23:
        return None
    minuto = 0
    if m["m"]:
        minuto = {"media": 30, "cuarto": 15}.get(m["m"], _numero(m["m"]) or 0)
    if m["menos"]:
        h, minuto = h - 1, 60 - {"cuarto": 15}.get(m["menos"], _numero(m["menos"]) or 0)
    periodo = (m["p"] or "").replace(" ", "")
    if periodo.startswith(("delatarde", "delanoche", "pm", "p.")) and h < 12:
        h += 12
    elif periodo.startswith("delmediodia") and h < 12:
        h = 12 if h == 12 else h + 12
    elif periodo.startswith(("delamanana", "delamadrugada", "am", "a.")) and h == 12:
        h = 0
    elif not periodo and 1 <= h <= 7:
        h += 12
    return h % 24, max(0, min(59, minuto))


def interpretar(texto, ahora=None):
    """Recordatorio a partir de lo dicho: texto (el qué), cuando (datetime o None), app, al_volver,
    al_hablar. `cuando` None y sin disparador = pendiente sin hora."""
    ahora = ahora or dt.datetime.now()
    plano = plegar(texto)
    quitar = []                       # tramos del texto que son el «cuándo», no el «qué»

    def usar(m):
        quitar.append(m.span())
        return m

    for m in _RELLENO.finditer(plano):
        usar(m)
    # De madrugada (antes de las 5) todavía es «ayer» para quien habla: a las 00:30 del viernes,
    # «mañana» y «el viernes» son este viernes, no el sábado ni el de la otra semana.
    base = ahora.date() - dt.timedelta(days=1) if ahora.hour < 5 else ahora.date()
    cuando = None
    m = _RELATIVO.search(plano)
    if m and _numero(m["n"]) is not None:
        usar(m)
        n, u = _numero(m["n"]), m["u"]
        delta = (dt.timedelta(minutes=n) if u.startswith("min") else dt.timedelta(hours=n) if u.startswith("hora")
                 else dt.timedelta(days=n) if u.startswith("dia") else dt.timedelta(weeks=n))
        cuando = ahora + delta
    elif m := _RELATIVO_FIJO.search(plano):
        usar(m)
        f = m["f"].replace(" ", "")
        cuando = ahora + dt.timedelta(hours=2 if f == "mastarde" else 1 if f == "enunahora" else 0,
                                      minutes=30 if f in ("enmediahora", "enunrato", "enunratico") else 0)

    if cuando is None:
        dia, hora = None, None
        if m := _DIA_RELATIVO.search(plano):
            usar(m)
            dia = ahora.date() if m["d"] == "hoy" else base + dt.timedelta(days=1 if m["d"] == "manana" else 2)
        elif m := _FECHA.search(plano):
            d = _numero(m["d"])
            if d:
                usar(m)
                mes = MESES.index(m["mes"]) + 1
                año = ahora.year + (1 if (mes, d) < (ahora.month, ahora.day) else 0)
                try:
                    dia = dt.date(año, mes, d)
                except ValueError:
                    dia = None
        elif m := _DIA_SEMANA.search(plano):
            usar(m)
            dias = (DIAS.index(m["dia"]) - base.weekday()) % 7
            dia = base + dt.timedelta(days=dias or 7)      # «el lunes» dicho un lunes = el otro
        elif m := _SEMANA.search(plano):
            usar(m)
            dia = ahora.date() + dt.timedelta(days=7 - ahora.weekday())
        if m := _FRANJA.search(plano):
            usar(m)
            dia = dia or ahora.date()
            hora = {"noche": (20, 0), "tarde": (16, 0), "manana": (9, 0)}[m["franja"]]
        if m := (_RANGO.search(plano) or _HORA.search(plano)):
            h = _hora_de(m)
            if h:
                usar(m)
                hora = h
        elif m := _MEDIODIA.search(plano):
            usar(m)
            hora = (12, 0) if m["x"] == "mediodia" else (23, 59)
        if dia or hora:
            hora = hora or (HORA_POR_DEFECTO, 0)
            cuando = dt.datetime.combine(dia or ahora.date(), dt.time(*hora))
            if dia is None and cuando <= ahora:
                cuando += dt.timedelta(days=1)

    app = al_volver = al_hablar = None
    if m := _HABLAR.search(plano):
        usar(m)
        al_hablar = True
    elif m := _VOLVER.search(plano):
        usar(m)
        al_volver = True
    elif m := _APP.search(plano):
        usar(m)
        app = m["app"]

    return Recordatorio(texto=_que(texto, quitar), cuando=cuando, app=app, al_volver=al_volver,
                        al_hablar=al_hablar)


def _que(texto, quitar):
    """El texto sin los tramos de tiempo/disparador, sin «recuérdame que…» ni conectores sueltos."""
    partes, fin = [], 0
    for a, b in sorted(quitar):
        if a >= fin:
            partes.append(texto[fin:a])
            fin = b
    partes.append(texto[fin:])
    que = re.sub(r"\s+", " ", " ".join(partes)).strip()
    if m := _PEDIDO.match(plegar(que)):
        que = que[m.end():]
    if m := _PENDIENTES_COLA.search(plegar(que)):
        que = que[:m.start()]
    if m := _SOBRA_INICIO.match(plegar(que)):
        que = que[m.end():]
    if m := _SOBRA_FIN.search(plegar(que)):
        que = que[:m.start()]
    return re.sub(r"\s+", " ", que).strip()


# --- Decirlo en voz alta ----------------------------------------------------------------------------
_A_SEGUNDA = {"tengo": "tienes", "debo": "debes", "necesito": "necesitas", "quiero": "quieres",
              "voy": "vas", "puedo": "puedes", "estoy": "estás", "soy": "eres", "mi": "tu", "mis": "tus",
              "me": "te", "conmigo": "contigo", "hago": "haces", "salgo": "sales", "llamo": "llamas",
              "pago": "pagas", "entrego": "entregas", "compro": "compras", "termino": "terminas",
              "yo": "tú", "mío": "tuyo", "mía": "tuya"}


# Infinitivos con enclítico «me» (alistarme, llamándome): el «me» pasa a «te».
_ENCLITICO_ME = re.compile(r"(?:arme|erme|irme|andome|iendome)$")
_ENCLITICO_NO = {"firme", "afirme", "duerme", "enferme"}


def _enclitico_a_te(w):
    """«alistarme» -> «alistarte» (conserva la tilde y la mayúscula). None si no aplica."""
    f = plegar(w)
    if len(w) > 5 and f.endswith("me") and f not in _ENCLITICO_NO and _ENCLITICO_ME.search(f):
        return w[:-2] + ("T" if w[-2] == "M" else "t") + "e"
    return None


_RESPUESTA_DE_CHAT = re.compile(r"^\W*(?:claro|aqui|recordatorio:|nota:)")


def sintetizar_texto(texto, llamar):
    """Nota corta del recordatorio con el LLM (`llamar(prompt) -> str`), o None si la respuesta no sirve."""
    crudo = llamar(PROMPT_RECORDATORIO.format(texto=texto)) or ""
    limpio = crudo.strip().strip("\"«»“”'").strip().rstrip(".").strip()
    if not limpio or "\n" in limpio or len(limpio) > max(len(texto), 30):
        return None
    comparten = ({plegar(w) for w in re.findall(r"\w+", texto) if len(w) >= 4}
                 & {plegar(w) for w in re.findall(r"\w+", limpio) if len(w) >= 4})
    if not comparten or _RESPUESTA_DE_CHAT.match(plegar(limpio)):
        return None
    return limpio


def a_segunda_persona(texto):
    """«tengo que llamar a mi mamá» -> «tienes que llamar a tu mamá» (para decírtelo de vuelta)."""
    def cambiar(m):
        w = m.group()
        nuevo = _A_SEGUNDA.get(w.lower())
        if not nuevo:
            return _enclitico_a_te(w) or w
        return nuevo.capitalize() if w[0].isupper() else nuevo
    return re.sub(r"\w+", cambiar, texto)


def describir_hora(h, m):
    if h == 12 and m == 0:
        return "al mediodía"
    franja = ("de la madrugada" if h < 6 else "de la mañana" if h < 12 else "de la tarde" if h < 19
              else "de la noche")
    h12 = h % 12 or 12
    base = "a la una" if h12 == 1 else f"a las {h12}"
    minutos = "" if m == 0 else " y media" if m == 30 else " y cuarto" if m == 15 else f" y {m}"
    return f"{base}{minutos} {franja}"


def describir_dia(dia, hoy):
    dias = (dia - hoy).days
    if dias == 0:
        return "hoy"
    if dias == 1:
        return "mañana"
    if dias == 2:
        return "pasado mañana"
    if 2 < dias < 7:
        return f"el {DIAS_HABLADOS[dia.weekday()]}"
    return f"el {DIAS_HABLADOS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}"


def describir_cuando(cuando, ahora):
    """«en 20 minutos», «hoy a las 3 de la tarde», «el viernes a las 9 de la mañana»."""
    falta = cuando - ahora
    if dt.timedelta(0) < falta <= dt.timedelta(minutes=90) and cuando.date() == ahora.date():
        minutos = round(falta.total_seconds() / 60)
        return f"en {minutos} minuto{'s' if minutos != 1 else ''}" if minutos < 60 else "en una hora" \
            if minutos <= 65 else f"en {minutos} minutos"
    return f"{describir_dia(cuando.date(), ahora.date())} {describir_hora(cuando.hour, cuando.minute)}"


def describir_retraso(cuando, ahora):
    """«hace 2 horas» si un aviso llega tarde (estabas lejos del computador), o "" si llega a tiempo."""
    tarde = (ahora - cuando).total_seconds() / 60
    if tarde < 10:
        return ""
    if tarde < 90:
        return f"hace {round(tarde)} minutos"
    if tarde < 60 * 24:
        return f"hace {round(tarde / 60)} horas"
    return "hace unos días"


# --- Guardar ----------------------------------------------------------------------------------------
# Palabras de las órdenes («borra el recordatorio del médico»): no sirven para saber cuál tachar.
_ORDEN = {"borra", "quita", "elimina", "cancela", "recordatorio", "recordatorios", "pendiente", "pendientes",
          "marca", "como", "hecho", "listo", "hice", "termine", "tacha", "saca", "que", "del", "las", "los",
          "mis", "tengo", "una", "uno", "para", "con"}


def _palabras(texto):
    return {w for w in re.findall(r"\w+", plegar(texto)) if len(w) > 2 and w not in _ORDEN}


class Almacen:
    """Recordatorios en un JSON. Seguro entre hilos (el vigilante y los tools lo usan a la vez)."""

    def __init__(self, ruta):
        self.ruta = ruta
        self._candado = threading.RLock()
        self._datos = {"recordatorios": [], "ultimo_resumen": None}
        if os.path.exists(ruta):
            try:
                with open(ruta, encoding="utf-8") as f:
                    self._datos.update(json.load(f))
            except (OSError, ValueError) as e:
                print(f"[RECORDATORIOS] No pude leer {ruta}: {e}. Empiezo vacío (el archivo queda igual).",
                      flush=True)
                self.ruta = ruta + ".nuevo"

    def _guardar(self):
        tmp = self.ruta + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._datos, f, ensure_ascii=False, indent=2, default=str)
        os.replace(tmp, self.ruta)

    def agregar(self, r, ahora=None):
        ahora = ahora or dt.datetime.now()
        nuevo = {"id": uuid.uuid4().hex[:8], "texto": r.texto, "creado": ahora.isoformat(timespec="seconds"),
                 "cuando": r.cuando.isoformat(timespec="minutes") if r.cuando else None, "app": r.app,
                 "al_volver": bool(r.al_volver), "al_hablar": bool(r.al_hablar), "avisado": False,
                 "hecho": False}
        with self._candado:
            self._datos["recordatorios"].append(nuevo)
            self._guardar()
        return Recordatorio(nuevo)

    def activos(self):
        with self._candado:
            return [Recordatorio(r) for r in self._datos["recordatorios"] if not r["hecho"]]

    def marcar(self, ident, **campos):
        with self._candado:
            for r in self._datos["recordatorios"]:
                if r["id"] == ident:
                    r.update(campos)
            self._guardar()

    def buscar(self, texto):
        """El recordatorio activo que más palabras comparte con `texto` (o None)."""
        clave = _palabras(texto)
        mejor = max(self.activos(), key=lambda r: len(_palabras(r.texto) & clave), default=None)
        return mejor if mejor and _palabras(mejor.texto) & clave else None

    def resumen_hecho_hoy(self, hoy):
        with self._candado:
            return self._datos.get("ultimo_resumen") == hoy.isoformat()

    def marcar_resumen(self, hoy):
        with self._candado:
            self._datos["ultimo_resumen"] = hoy.isoformat()
            self._guardar()


def cuando_de(r):
    return dt.datetime.fromisoformat(r.cuando) if r.cuando else None
