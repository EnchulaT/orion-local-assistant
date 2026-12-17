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
import calendar
import datetime as dt
import json
import os
import re
import threading
import unicodedata
import uuid

from llm.prompts import PROMPT_DECIR_RECORDATORIO, PROMPT_RECORDATORIO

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
    r"^\W*(?:(?:oye|hey|bmo|vimo|bimo|ori[oó]n|oriel|uriel|orien|oriol)\W+)*(?:por\s+favor\s+)?"
    r"(?:recuerdame|recuerdanos|(?:necesito\s+que\s+)?me\s+recuerdes|recuerda|no\s+me\s+dejes\s+olvidar"
    r"|anota(?:me)?|apunta(?:me)?"
    r"|(?:necesito\s+que\s+)?(?:me\s+)?(?:agrega(?:me|s)?|pon(?:me)?|pongas|crea(?:me|s)?)\s+un\s+recordatorio"
    r"(?:\s+para)?|agrega(?:me)?)"
    r"\W*(?:(?:que|de|a|en\s+mis\s+pendientes)\s+)?")

# D02: intención afirmativa explícita de crear un recordatorio. Se evalúa antes de escribir y
# también antes de dejar que el router o un atajo activen la herramienta. Una cita, una negación o
# una mención del tipo «creado por quién» no piden crear nada.
_CITAS = re.compile(r'"[^"\n]*"|«[^»\n]*»|“[^”\n]*”|\'[^\'\n]{2,}\'')
_ORDEN_RECORDATORIO = re.compile(
    r"\b(?:recuerdame|recuerdanos|(?:necesito\s+que\s+)?me\s+recuerdes|"
    r"no\s+me\s+dejes\s+olvidar|anota(?:me)?|apunta(?:me)?|"
    r"(?:agrega(?:me|s)?|pon(?:me)?|pongas|crea(?:me|s)?|programa(?:me)?)\s+un\s+recordatorio|"
    r"agrega(?:me)?\b[^.!?]*\b(?:a|en)\s+(?:mis\s+)?pendientes|"
    r"recuerda\s+que\b[^.!?]*\b(?:manana|hoy|a\s+las?|en\s+\d+|lunes|martes|miercoles|jueves"
    r"|viernes|sabado|domingo|esta\s+(?:noche|tarde)|proxima)\b)\b")
_NEGADO = re.compile(r"\bno\s+(?:quiero|necesito|hace\s+falta|quieras|necesites)\b"
                     r"|\bno\s+me\s+(?:recuerdes|anotes|apuntes|pongas|crees|agregues)\b")
_REPORTE_PREVIO = re.compile(r"\b(?:dijo|dice|decia|pregunto|pregunta|escribio|menciono|comento|conto"
                             r"|leyo|segun)\b[^.!?]*(?:[:;]|que)\s*(?:por\s+favor\s+)?$")


def pide_recordatorio(texto):
    """¿La frase pide de forma afirmativa que se cree un recordatorio?

    No basta con que aparezca la palabra «recordatorio»: una pregunta, una cita, una mención o una
    negación no autorizan a escribir. Una petición válida puede ser «recuérdame…», «necesito que me
    recuerdes…», «ponme un recordatorio…», «anota…» o «agrega … a mis pendientes»."""
    plano = plegar(texto or "")
    if not plano.strip() or _NEGADO.search(plano):
        return False
    sin_citas = _CITAS.sub(" ", plano)
    for m in _ORDEN_RECORDATORIO.finditer(sin_citas):
        if not _REPORTE_PREVIO.search(sin_citas[:m.start()][-100:]):
            return True
    return False


# D06: contexto de agenda en la sesión. Un seguimiento breve («¿Y mañana?», «para mañana»)
# hereda el tema de la consulta anterior y cambia solo el periodo; una interjección de
# reconocimiento no borra ese contexto. Cualquier otro turno lo invalida en agent.py.
_SEGUIMIENTO_AGENDA = re.compile(
    r"^\W*(?:y\s+)?(?:para\s+)?(?P<p>hoy|manana|(?:esta|la)\s+semana|la\s+proxima\s+semana"
    r"|pendientes?|lo\s+pendiente)\W*$")
_RECONOCIMIENTO = re.compile(
    r"^\W*(?:si|no|ok|okay|vale|seguro|claro|de\s+acuerdo|entendido|entiendo|perfecto|bien|aja"
    r"|gracias|listo|dale)\W*$")


def periodo_de_consulta(texto):
    """Periodo de una consulta de agenda: hoy, manana, semana o todo."""
    plano = plegar(texto or "")
    if "semana" in plano:
        return "semana"
    if "manana" in plano and "pasado" not in plano:
        return "manana"
    if "hoy" in plano:
        return "hoy"
    return "todo"


def intervalo_de_periodo(texto, ahora):
    """(inicio, fin) del periodo pedido, en hora local, con el inicio incluido y el fin excluido.
    Semana = lunes 00:00 a lunes 00:00. None si la frase no pide un periodo."""
    plano = plegar(texto or "")
    hoy = datetime_dia(ahora)
    if "semana" in plano:
        lunes = hoy - dt.timedelta(days=hoy.weekday())
        if "proxima" in plano or "que viene" in plano:
            lunes += dt.timedelta(days=7)
        inicio, fin = lunes, lunes + dt.timedelta(days=7)
    elif "pasado manana" in plano:
        inicio, fin = hoy + dt.timedelta(days=2), hoy + dt.timedelta(days=3)
    elif "manana" in plano:
        inicio, fin = hoy + dt.timedelta(days=1), hoy + dt.timedelta(days=2)
    elif "hoy" in plano:
        inicio, fin = hoy, hoy + dt.timedelta(days=1)
    else:
        return None
    return (dt.datetime.combine(inicio, dt.time()), dt.datetime.combine(fin, dt.time()))


def datetime_dia(ahora):
    """El día de quien habla: antes de las 5 todavía es «ayer»."""
    return ahora.date() - dt.timedelta(days=1) if ahora.hour < 5 else ahora.date()


def periodo_de_seguimiento(texto):
    """Periodo de un seguimiento breve de agenda, o None si la frase no es un seguimiento."""
    m = _SEGUIMIENTO_AGENDA.match(plegar(texto or ""))
    if not m:
        return None
    p = m["p"]
    if "semana" in p:
        return "semana"
    if p.startswith(("pendiente", "lo pendiente")):
        return "todo"
    return "hoy" if p == "hoy" else "manana"


def consulta_de_periodo(periodo):
    """Frase canónica para volver a consultar la agenda en un periodo heredado."""
    return {"hoy": "¿qué tengo hoy?", "manana": "¿qué tengo mañana?",
            "semana": "¿qué tengo esta semana?", "todo": "¿qué tengo pendiente?"}.get(
                periodo, "¿qué tengo pendiente?")


def es_reconocimiento(texto):
    """«seguro», «sí», «ok»… no cambian el tema de la agenda."""
    return bool(_RECONOCIMIENTO.match(plegar(texto or "")))
_PENDIENTES_COLA = re.compile(r"\s*(?:a|en)\s+(?:mis\s+)?(?:pendientes|recordatorios|lista)\s*$")
_SOBRA_INICIO = re.compile(r"^(?:[\W_]|(?:que|de|y|el|para|recuerdame|a)\b)+")
_SOBRA_FIN = re.compile(r"(?:[\W_]|\b(?:que|y|de|el|para|recuerdame|a|las?))+$")


def plazo_de_posponer(texto, ahora=None, por_defecto_min=10):
    """Cuándo vuelve a avisar un recordatorio pospuesto: «en diez minutos», «media hora», «mañana a las 9».
    Sin plazo dicho, `por_defecto_min` minutos."""
    ahora = ahora or dt.datetime.now()
    plano = plegar(texto or "")
    plano = re.sub(r"\b(?:y\s+)?media\s+hora\b", "30 minutos", plano)
    plano = re.sub(r"^(?:.*?\b)?(?:(?:en|dentro\s+de|por)\s+)?(?=\d|(?:un|una|dos|tres|cinco|diez|quince|veinte|treinta)\b)",
                   "en ", plano) if "minuto" in plano or "hora" in plano else plano
    c = interpretar("recuerdame x " + plano, ahora).get("cuando")
    if isinstance(c, str):
        c = dt.datetime.fromisoformat(c)
    return c if c and c > ahora else ahora + dt.timedelta(minutes=por_defecto_min)


_DIJO_HORA = re.compile(r"\ba\s+las?\b|\bde\s+la\s+(?:manana|tarde|noche|madrugada)\b|\bmediodia\b|\bmedianoche\b"
                        r"|\ben\s+(?:\d+|\w+)\s+(?:minutos?|horas?)\b|\b\d{1,2}:\d{2}\b")


def nueva_fecha(texto, ahora, anterior=None):
    """La fecha a la que se pasa un recordatorio. Si solo se dijo el día, conserva la hora de `anterior`;
    si solo se dijo la hora, conserva su día. None si no se dijo cuándo."""
    plano = plegar(texto or "")
    c = interpretar("recuerdame x " + plano, ahora).get("cuando")
    if c is None:
        return None
    dijo_hora = bool(_DIJO_HORA.search(plano))
    if anterior and not dijo_hora:
        return c.replace(hour=anterior.hour, minute=anterior.minute)
    if anterior and dijo_hora and not re.search(
            r"\b(?:hoy|manana|pasado|lunes|martes|miercoles|jueves|viernes|sabado|domingo|\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)|proxim|semana|en\s+\w+\s+(?:minutos?|horas?|dias?))", plano):
        return anterior.replace(hour=c.hour, minute=c.minute)
    return c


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


_REPITE = re.compile(
    rf"\b(?:todos\s+los\s+(?:dias|(?P<d1>{'|'.join(DIAS)}))|cada\s+(?:dia|(?P<d2>{'|'.join(DIAS)}))"
    r"|diariamente|todas\s+las\s+semanas|cada\s+semana|semanalmente)\b")


_MENSUAL = re.compile(
    rf"\b(?:(?:el\s+)?(?P<ult>ultimo\s+dia)\s+de\s+cada\s+mes"
    rf"|(?:el\s+)?(?P<dm>{_NUM})\s+de\s+cada\s+mes"
    rf"|(?:cada\s+mes|todos\s+los\s+meses|mensualmente)(?:\s+(?:el|los)\s+(?P<dm2>{_NUM}))?)\b")


def _en_mes(año, mes, dia, hora):
    """El `dia` del mes pedido; si ese mes no lo tiene (31 en abril, 30 en febrero) cae en su último día."""
    ultimo = calendar.monthrange(año, mes)[1]
    return dt.datetime(año, mes, min(dia, ultimo), *hora)


def _mes_siguiente(año, mes):
    return (año + 1, 1) if mes == 12 else (año, mes + 1)


def repetir_de(repite):
    """R06: la serie como texto canónico para el esquema de la revisión con modelo: «» (no se repite),
    «diaria», «semanal» (el día sale de `cuando`) o «mensual:<día>» (el 31 se conserva aunque el mes tenga menos)."""
    if not repite:
        return ""
    tipo = repite.get("tipo")
    if tipo == "mensual":
        return f"mensual:{int(repite['dia'])}"
    if tipo in ("diaria", "semanal"):
        return tipo
    raise ValueError(f"serie desconocida: {tipo!r}")


def siguiente_ocurrencia(cuando, repite, ahora):
    """La primera ocurrencia de la serie posterior a `ahora` (las perdidas durante una suspensión no se acumulan)."""
    if repite.get("tipo") == "mensual":      # el día pedido se conserva aparte: un 31 vuelve al 31 tras febrero
        hora, dia = (cuando.hour, cuando.minute), repite["dia"]
        año, mes = cuando.year, cuando.month
        while True:
            año, mes = _mes_siguiente(año, mes)
            c = _en_mes(año, mes, dia, hora)
            if c > ahora:
                return c
    paso = dt.timedelta(days=7 if repite.get("tipo") == "semanal" else 1)
    n = max(1, -((cuando - ahora) // paso) if ahora >= cuando else 1)
    while cuando + paso * n <= ahora:
        n += 1
    return cuando + paso * n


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
    repite, dia_serie, dia_mes = None, None, None
    if m := _MENSUAL.search(plano):
        usar(m)
        dia_mes = 31 if m["ult"] else _numero(m["dm"] or m["dm2"] or "") or ahora.day
        if 1 <= dia_mes <= 31:
            repite = {"tipo": "mensual", "dia": dia_mes}
    elif m := _REPITE.search(plano):
        usar(m)
        dia_serie = m["d1"] or m["d2"]
        semanal = bool(dia_serie) or "semana" in m[0]
        repite = {"tipo": "semanal" if semanal else "diaria"}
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

    if repite and repite["tipo"] == "mensual":      # este mes si aún no pasó, si no el siguiente
        hora = (cuando.hour, cuando.minute) if cuando else (HORA_POR_DEFECTO, 0)
        cuando = _en_mes(ahora.year, ahora.month, repite["dia"], hora)
        if cuando <= ahora:
            cuando = _en_mes(*_mes_siguiente(ahora.year, ahora.month), repite["dia"], hora)
    elif repite:        # la primera ocurrencia: hoy/su día si la hora aún no pasó, si no la siguiente
        hora = (cuando.hour, cuando.minute) if cuando else (HORA_POR_DEFECTO, 0)
        dia = ahora.date()
        if dia_serie:
            dia += dt.timedelta(days=(DIAS.index(dia_serie) - dia.weekday()) % 7)
        cuando = dt.datetime.combine(dia, dt.time(*hora))
        if cuando <= ahora:
            cuando += dt.timedelta(days=7 if repite["tipo"] == "semanal" else 1)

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
                        al_hablar=al_hablar, repite=repite)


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


def _numeros_y_horas(texto):
    """Lo que no se puede perder al reformular: cifras y palabras de hora/día."""
    p = plegar(texto)
    return set(re.findall(r"\d+", p)) | (set(re.findall(r"\w+", p)) & (
        set(DIAS) | set(MESES) | {"hoy", "manana", "pasado", "tarde", "noche", "mediodia", "medianoche"}
        | set(_NUMEROS)))


_NEGACIONES = frozenset({"no", "sin", "nunca", "jamas", "tampoco", "ninguno", "ninguna", "nadie", "nada", "ni"})


def _datos_protegidos(texto):
    """Fechas, cifras y negaciones que deben coincidir al reformular (ni faltar ni añadirse)."""
    return _numeros_y_horas(texto), frozenset(re.findall(r"\w+", plegar(texto))) & _NEGACIONES


def con_sus_palabras(texto, llamar):
    """El aviso `texto` dicho con naturalidad por el LLM (`llamar(prompt) -> str`), o None si la
    respuesta no sirve (vacía, larguísima, o cambió una fecha, cifra o negación)."""
    crudo = (llamar(PROMPT_DECIR_RECORDATORIO.format(texto=texto)) or "").strip().strip("\"«»“”'").strip()
    if not crudo or len(crudo) > 2 * len(texto) + 60 or "\n\n" in crudo:
        return None
    crudo = " ".join(crudo.split())
    # Sin «Entiendo.» al principio ni «¿Qué necesitas hacer hoy?» al final (core/estilo.py).
    from core.estilo import FiltroFrases
    filtro = FiltroFrases(0, sin_relleno=True)
    crudo = " ".join(f for f in re.split(r"(?<=[.!?])\s+", crudo) if filtro.pasa(f)).strip()
    if not crudo:
        return None
    if _datos_protegidos(texto) != _datos_protegidos(crudo):
        return None
    contenido = {plegar(w) for w in re.findall(r"\w+", texto) if len(w) >= 5}
    if contenido and not contenido & {plegar(w) for w in re.findall(r"\w+", crudo)}:
        return None
    return crudo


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
    if 1 < dias < 7:          # «el lunes», no «pasado mañana»: así se entiende sin hacer cuentas (12-dic)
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


def _parecida(a, b):
    import difflib
    if a == b:
        return True
    if min(len(a), len(b)) >= 5 and (a in b or b in a):
        return True
    return min(len(a), len(b)) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.75


def _coinciden(palabras_rec, clave):
    """Cuántas palabras de `clave` tienen una parecida en el recordatorio."""
    return sum(any(_parecida(p, q) for q in palabras_rec) for p in clave)


def registro_nuevo(r, ahora=None, literal=None):
    """El dict que se guarda por un recordatorio recién interpretado."""
    ahora = ahora or dt.datetime.now()
    nuevo = {"id": uuid.uuid4().hex[:8], "texto": r.texto, "creado": ahora.isoformat(timespec="seconds"),
             "cuando": r.cuando.isoformat(timespec="minutes") if r.cuando else None, "app": r.app,
             "al_volver": bool(r.al_volver), "al_hablar": bool(r.al_hablar), "avisado": False,
             "hecho": False}
    if literal:
        nuevo["literal"] = literal
    if r.get("repite"):
        nuevo["repite"] = r["repite"]
        nuevo["serie"] = r.get("serie") or nuevo["id"]
    return nuevo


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

    def agregar(self, r, ahora=None, literal=None):
        nuevo = registro_nuevo(r, ahora, literal)
        with self._candado:
            self._datos["recordatorios"].append(nuevo)
            self._guardar()
        return Recordatorio(nuevo)

    def agregar_siguiente(self, r, ahora=None):
        """R06: añade la ocurrencia siguiente de una serie solo si esa serie no tiene ya una con esa fecha.
        Comprobar y añadir es una sola operación: dos revisiones a la vez no la duplican. Devuelve el
        recordatorio nuevo o None."""
        serie, cuando = r.get("serie"), r.cuando.isoformat(timespec="minutes")
        with self._candado:
            if any((x.get("serie") or x["id"]) == serie and x.get("cuando") == cuando
                   for x in self._datos["recordatorios"]):
                return None
            return self.agregar(r, ahora)

    def _filas(self):
        with self._candado:
            return [dict(r) for r in self._datos["recordatorios"]]

    def activos(self):
        return [Recordatorio(r) for r in self._filas() if not r["hecho"]]

    def historicos(self):
        """Los ya completados. Verlos no los reactiva."""
        return [Recordatorio(r) for r in self._filas() if r["hecho"]]

    def restaurar(self, ident):
        """Devuelve un completado a pendientes. Queda como avisado: no vuelve a sonar solo."""
        if not any(r.id == ident for r in self.historicos()):
            return False
        self.marcar(ident, motivo="restaurado", hecho=False, avisado=True)
        return True

    def marcar(self, ident, motivo=None, **campos):
        """`motivo` es para el historial, que solo guarda el almacén SQLite."""
        with self._candado:
            for r in self._datos["recordatorios"]:
                if r["id"] == ident:
                    r.update(campos)
            self._guardar()

    def resumir(self, ident, anterior, nota):
        """No sobrescribir una edición, completar ni reactivar un aviso ya atendido."""
        with self._candado:
            for r in self._datos["recordatorios"]:
                if r["id"] == ident and not r["hecho"] and r["texto"] == anterior and nota != anterior:
                    r.update(texto=nota, original=anterior)
                    self._guardar()
                    return True
        return False

    def buscar(self, texto):
        """El recordatorio activo que más palabras comparte con `texto` (o None). Las palabras se comparan
        «parecidas»: «entrenar a Bimo» encuentra «reentrenar a Vimo» (el STT cambia letras, 12-dic)."""
        clave = _palabras(texto)
        mejor = max(self.activos(), key=lambda r: _coinciden(_palabras(r.texto), clave), default=None)
        return mejor if mejor and _coinciden(_palabras(mejor.texto), clave) else None

    def resumen_hecho_hoy(self, hoy):
        with self._candado:
            return self._datos.get("ultimo_resumen") == hoy.isoformat()

    def marcar_resumen(self, hoy):
        with self._candado:
            self._datos["ultimo_resumen"] = hoy.isoformat()
            self._guardar()


def cuando_de(r):
    return dt.datetime.fromisoformat(r.cuando) if r.cuando else None
