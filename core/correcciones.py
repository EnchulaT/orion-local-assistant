"""Tabla personal de correcciones del STT: {"lo que oye": "lo que debe decir"}.

Se compara sin tildes ni mayúsculas (como tools.registry._fold, 1 carácter -> 1 carácter, así
las posiciones del texto original sirven) y por palabra completa: «bimo» corrige «Bimo, abre»,
pero no «bimotor». Las frases largas ganan a las palabras sueltas. Lo tuyo va en config.local.json.
"""
import re
import unicodedata


def _plegar(texto):
    out = []
    for ch in texto:
        base = unicodedata.normalize("NFD", ch)[:1] or ch
        out.append(base.lower()[:1] or base)
    return "".join(out)


def corregir(texto, tabla):
    """Texto con las correcciones de `tabla` aplicadas (sin cambios si la tabla está vacía)."""
    if not tabla or not texto:
        return texto
    claves = sorted((_plegar(k) for k in tabla), key=len, reverse=True)
    mapa = {_plegar(k): v for k, v in tabla.items()}
    patron = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in claves) + r")(?!\w)")
    plegado = _plegar(texto)
    partes, pos = [], 0
    for m in patron.finditer(plegado):
        clave = _clave_de(m.group(1), mapa)
        partes.append(texto[pos:m.start()])
        partes.append(mapa[clave])
        pos = m.end()
    partes.append(texto[pos:])
    return "".join(partes)


def _clave_de(encontrado, mapa):
    """La clave de la tabla que corresponde al trozo encontrado (los espacios pueden ser varios)."""
    normal = " ".join(encontrado.split())
    for k in mapa:
        if " ".join(k.split()) == normal:
            return k
    raise KeyError(encontrado)
