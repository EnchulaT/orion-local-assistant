"""Números y duraciones dichos en español («diez minutos», «treinta y cinco», «hora y media»).

Los usa el router de tools (llm/router_fg.corregir_args): el router afinado elige bien la tool pero
se equivoca en los números («diez minutos» → 900 s), así que los números salen de aquí, por reglas.
"""
import re
import unicodedata

_UNIDADES = {"cero": 0, "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
             "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
             "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18,
             "diecinueve": 19, "veinte": 20, "veintiun": 21, "veintiuno": 21, "veintiuna": 21,
             "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
             "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}
_DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
            "noventa": 90, "cien": 100, "ciento": 100}
_PALABRA = "|".join(sorted(list(_UNIDADES) + list(_DECENAS), key=len, reverse=True))
# Un número: cifras, o palabras como «treinta y cinco», «ciento veinte».
_NUMERO = re.compile(rf"\b(?:\d+(?:[.,]\d+)?|(?:{_PALABRA})(?:\s+y\s+(?:{_PALABRA})|\s+(?:{_PALABRA}))*)\b")
_SEGUNDOS = {"hora": 3600, "horas": 3600, "minuto": 60, "minutos": 60, "min": 60, "segundo": 1, "segundos": 1,
             "seg": 1}
_DURACION = re.compile(rf"(?P<n>{_NUMERO.pattern}|media)\s+(?P<u>horas?|minutos?|min|segundos?|seg)\b"
                       r"(?P<medio>\s+y\s+medi[ao])?")
_MEDIA_HORA = re.compile(r"\b(?:una\s+)?hora\s+y\s+media\b")


def plegar(texto):
    return "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")


def _valor(trozo):
    trozo = trozo.strip()
    if re.fullmatch(r"\d+(?:[.,]\d+)?", trozo):
        return float(trozo.replace(",", ".")) if re.search(r"[.,]", trozo) else int(trozo)
    total = 0
    for palabra in re.findall(r"[a-z]+", trozo):
        if palabra in _UNIDADES:
            total += _UNIDADES[palabra]
        elif palabra in _DECENAS:
            total += _DECENAS[palabra]
    return total


def numero(texto):
    """El primer número de la frase (int), o None. «pon el volumen en cero» → 0."""
    m = _NUMERO.search(plegar(texto))
    if not m:
        return None
    v = _valor(m.group())
    return int(v)


def duracion_segundos(texto):
    """Segundos de la duración dicha («diez minutos», «1 hora y 20 minutos», «hora y media»), o None."""
    t = plegar(texto)
    total, hubo = 0.0, False
    if _MEDIA_HORA.search(t):
        total, hubo = 5400, True
        t = _MEDIA_HORA.sub(" ", t)
    for m in _DURACION.finditer(t):
        n = 0.5 if m.group("n") == "media" else _valor(m.group("n"))
        if m.group("medio"):
            n += 0.5
        total += n * _SEGUNDOS[m.group("u")]
        hubo = True
    return int(round(total)) if hubo else None


_OPERADORES = {"mas": "+", "menos": "-", "por": "*", "entre": "/", "dividido por": "/",
               "dividido entre": "/", "multiplicado por": "*"}
# La duración admite sumas implícitas. Para cuentas exigimos un solo número por lado.
_UNIDAD_SIMPLE = "|".join(k for k, v in _UNIDADES.items() if 0 < v < 10)
_DECENA_SIMPLE = "|".join(k for k, v in _DECENAS.items() if v < 100)
_MENOR_CIEN = rf"(?:{'|'.join(_UNIDADES)}|(?:{_DECENA_SIMPLE})(?: y (?:{_UNIDAD_SIMPLE}))?)"
_CENTENAS = {nombre: n * 100 for n, nombre in enumerate(
    "ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split(), 1)}
_CUENTA = re.compile(r"(?:y )?(?:calcula(?:me)?|cuanto (?:es|da|son)|cual es) (.+?)(?: por favor)?")


def _grupo(texto):
    if re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", texto):
        return _valor(texto)
    if texto == "cien":
        return 100
    primero, _, resto = texto.partition(" ")
    centenas = _CENTENAS.get(primero, 0)
    if centenas:
        if not resto:
            return centenas if centenas != 100 else None
        texto = resto
    if re.fullmatch(_MENOR_CIEN, texto):
        return centenas + _valor(texto)
    return None


def _operando(texto):
    grupos = re.split(r"\bmil\b", texto.strip())
    if len(grupos) == 1:
        return _grupo(grupos[0])
    if len(grupos) == 2:
        miles = _grupo(grupos[0].strip()) if grupos[0] else 1
        resto = _grupo(grupos[1].strip()) if grupos[1] else 0
        if isinstance(miles, int) and isinstance(resto, int) and 0 <= resto < 1000:
            return miles * 1000 + resto
    return None


def expresion_hablada(texto):
    """Reconoce una operación completa, sin aceptar fragmentos de cuentas más largas."""
    plano = " ".join(plegar(texto).strip(" ¿?¡!.,").split())
    if len(plano) > 200:
        return None
    m = _CUENTA.fullmatch(plano)
    cuenta = m[1] if m else plano
    cifras = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*([x×*+÷/-])\s*([0-9]+(?:[.,][0-9]+)?)", cuenta)
    if cifras:
        op = {"x": "*", "×": "*", "÷": "/"}.get(cifras[2], cifras[2])
        return f"{_valor(cifras[1])}{op}{_valor(cifras[3])}"
    potencia = re.fullmatch(r"(.+) al (cuadrado|cubo)(?:,? cuanto es)?", cuenta)
    if potencia:
        valor = _operando(potencia[1])
        exponente = 2 if potencia[2] == "cuadrado" else 3
        return f"{valor}**{exponente}" if valor is not None else None
    if m or cuenta.startswith(("raiz ", "la raiz ")):
        raiz = re.fullmatch(r"(?:la )?raiz cuadra(?:da)? de (.+)", cuenta)
        if raiz:
            valor = _operando(raiz[1])
            return f"sqrt({valor})" if valor is not None else None
        for palabra, op in _OPERADORES.items():
            izquierda, separador, derecha = cuenta.partition(f" {palabra} ")
            if separador:
                a, b = _operando(izquierda), _operando(derecha)
                if a is not None and b is not None:
                    return f"{a}{op}{b}"
    return None


_CARDINALES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
               "dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro "
               "veinticinco veintiséis veintisiete veintiocho veintinueve").split()


def _cardinal(n, apocopar=False):
    if n < 30:
        if apocopar and n in (1, 21):
            return "un" if n == 1 else "veintiún"
        return _CARDINALES[n]
    if n == 100:
        return "cien"
    if n < 100:
        decenas, resto = divmod(n, 10)
        base = next(k for k, v in _DECENAS.items() if v == decenas * 10)
        return base + (" y " + _cardinal(resto, apocopar) if resto else "")
    if n < 1000:
        centenas, resto = divmod(n, 100)
        base = next(k for k, v in _CENTENAS.items() if v == centenas * 100)
    elif n < 1000000:
        miles, resto = divmod(n, 1000)
        base = "mil" if miles == 1 else _cardinal(miles, True) + " mil"
    else:
        millones, resto = divmod(n, 1000000)
        base = "un millón" if millones == 1 else _cardinal(millones, True) + " millones"
    return base + (" " + _cardinal(resto, apocopar) if resto else "")


def numeros_para_voz(texto):
    """Expande cardinales aislados. Conserva códigos, horas y decimales."""
    return re.sub(r"(?<![\w:])(?<!\d[.,])([1-9][0-9]{1,8})(?![\w:]|[.,]\d)",
                  lambda m: _cardinal(int(m[1])), texto)
