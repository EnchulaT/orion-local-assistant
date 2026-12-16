"""Router de tools sin entrenamiento externo: ¿qué herramienta pide esta frase?

Un kNN sobre n-gramas de caracteres (TF-IDF): cada tool tiene ejemplos y la frase nueva se parece
más o menos a ellos. Los n-gramas aguantan los errores del STT («Abro YouTube», «Buscan internet»,
«temporisador») mejor que comparar palabras. La clase `None` es «sin tool» (charla).

Los ejemplos salen de lo que BMO ya tiene, sin entrenar nada fuera:
  - las frases «Use when the user says things like: "…"» de la descripción de cada tool,
  - las frases-atajo amigables del registro (`pon {consulta} en youtube`),
  - los few-shots del prompt (usuario → tool, o → charla),
  - y lo aprendido de los logs (`ejemplos_aprendidos`): lo que se resolvió por atajo y las llamadas
    del LLM que no fueron corregidas en el turno siguiente.

Medido en benchmarks/results/router.md. Solo lo usan los benchmarks por ahora.
"""
import re
from collections import namedtuple

from sklearn.feature_extraction.text import TfidfVectorizer

from tools.registry import _fold

_COMILLAS = re.compile(r'"([^"]{3,80})"')
_HUECO = re.compile(r"\{\w+\}")
_ESPACIOS = re.compile(r"\s+")
# Cómo oye el STT el nombre de BMO al principio de la frase: no dice nada de la tool.
_NOMBRE = re.compile(r"^\W*(?:oye|hey|hola)?\W*(?:bmo|vimo|bimo|pimo|vimos|bimu|oriel|uriel|orien|oriol)\b\W*")
# Correcciones del usuario en el turno siguiente: la llamada anterior no se aprende.
_CORRECCION = re.compile(r"^\W*(?:no\b|eso no|para\b|cancela|detente|alto\b)")

Turno = namedtuple("Turno", "texto tool ruta args", defaults=(None,))


def normalizar(texto):
    t = _fold(texto or "")
    t = _NOMBRE.sub("", t)
    return _ESPACIOS.sub(" ", re.sub(r"[^\w\s]", " ", t)).strip()


def frases_de_descripcion(descripcion):
    """Las frases de ejemplo entre comillas tras «things like:» (si las hay)."""
    _, sep, resto = (descripcion or "").partition("things like")
    return _COMILLAS.findall(resto) if sep else []


def limpiar_atajo(frase):
    return _HUECO.sub("algo", frase)


def atajos_del_registro():
    """(tool, frase) de las frases-atajo amigables (no los regex crudos)."""
    from tools.registry import _SHORTCUTS
    return [(s["tool"], s["source"]) for s in _SHORTCUTS if s["folded"]]


def ejemplos_base(tools, few_shot, atajos=()):
    """[(texto, tool | None)] a partir de los tools, los few-shots y los atajos."""
    ej = []
    for t in tools:
        fn = t.get("function") or {}
        nombre, desc = fn.get("name", ""), fn.get("description", "")
        ej.append((f"{nombre.replace('_', ' ')} {desc.partition('Use when')[0]}", nombre))
        ej.extend((f, nombre) for f in frases_de_descripcion(desc))
    ej.extend((limpiar_atajo(frase), tool) for tool, frase in atajos)
    for i, m in enumerate(few_shot):
        if m.get("role") != "user" or i + 1 >= len(few_shot):
            continue
        sig = few_shot[i + 1]
        llamadas = sig.get("tool_calls") or []
        ej.append((m["content"], llamadas[0]["function"]["name"] if llamadas else None))
    return ej


def turnos_de_log(lineas):
    """Turnos de un log de BMO: (texto oído, tool ejecutada o None, ruta atajo/llm/charla)."""
    turnos, actual = [], None
    for linea in lineas:
        m = re.match(r"^Heard[^:]*: '(.*)'\s*$", linea)
        if m:
            if actual:
                turnos.append(Turno(**actual))
            actual = {"texto": m.group(1), "tool": None, "ruta": "charla", "args": None}
            continue
        if actual is None:
            continue
        if re.match(r"^\[SHORTCUT\] \d+ órdenes", linea):      # varias órdenes: no es una sola tool
            actual.update(tool=None, ruta="varias")
            continue
        m = re.match(r"^\[(SHORTCUT|ROUTER|TOOL_LLM)\] ([a-z_]\w*)\s*(\{.*\})?\s*$", linea)
        if m and m.group(2) != "sin_tool" and actual["tool"] is None and actual["ruta"] != "varias":
            ruta = {"SHORTCUT": "atajo", "ROUTER": "router", "TOOL_LLM": "llm"}[m.group(1)]
            actual.update(tool=m.group(2), ruta=ruta, args=_dict(m.group(3)))
        m = re.match(r"^ACTION: (\w+)", linea)
        if m and actual["tool"] is None and actual["ruta"] != "varias":
            actual.update(tool=m.group(1), ruta="llm")
        if linea.startswith("[LAT]"):
            turnos.append(Turno(**actual))
            actual = None
    if actual:
        turnos.append(Turno(**actual))
    return turnos


def _dict(texto):
    import ast
    try:
        valor = ast.literal_eval(texto) if texto else None
    except (ValueError, SyntaxError):
        return None
    return valor if isinstance(valor, dict) else None


def ejemplos_aprendidos(turnos):
    """Lo que BMO puede aprender de sus logs: los atajos (seguros) y las llamadas del LLM que el
    usuario no corrigió en el turno siguiente. La charla no se aprende: los logs tienen mucho
    ruido del STT («¿Cuáles son las que se han hecho?») y pedidos que BMO no entendió."""
    ej = []
    for i, t in enumerate(turnos):
        if not t.tool:
            continue
        siguiente = turnos[i + 1].texto if i + 1 < len(turnos) else ""
        if t.ruta == "atajo" or not _CORRECCION.match(normalizar(siguiente)):
            ej.append((t.texto, t.tool))
    return ej


class Router:
    def __init__(self, ejemplos):
        vistos, textos, etiquetas = set(), [], []
        for texto, tool in ejemplos:
            n = normalizar(texto)
            if n and (n, tool) not in vistos:
                vistos.add((n, tool))
                textos.append(n)
                etiquetas.append(tool)
        self.etiquetas = etiquetas
        self.vectorizador = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
        self.matriz = self.vectorizador.fit_transform(textos)

    def ordenar(self, texto, k=None):
        """[(tool | None, parecido 0–1)] de mayor a menor; cada tool con su mejor ejemplo."""
        sim = (self.matriz @ self.vectorizador.transform([normalizar(texto)]).T).toarray().ravel()
        mejor = {}
        for etiqueta, s in zip(self.etiquetas, sim):
            if s > mejor.get(etiqueta, -1.0):
                mejor[etiqueta] = float(s)
        orden = sorted(mejor.items(), key=lambda par: par[1], reverse=True)
        return orden[:k] if k else orden
