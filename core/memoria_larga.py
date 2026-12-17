"""Memoria de largo plazo, 100 % local en SQLite (`memoria_larga.db`, ignorado por git).

Dos clases de datos:
  - «pedido»: lo que dices con «recuerda que…» (tools/mis_tools/memoria_larga.py).
  - «auto»: lo que el agente saca solo de la conversación, en segundo plano DESPUÉS de responder
    (`core/memoria_auto.py`), para no demorar la respuesta.

Para cada turno se buscan los pocos datos que tienen que ver con lo que dijiste (`buscar`, índice
FTS5 de SQLite: sin modelos de embeddings ni descargas, < 1 ms) y van pegados a tu mensaje, no al
system prompt, para no romper la caché del prompt de llama-server.

Lógica pura con la ruta como parámetro, para probarla sin tocar datos reales. Si existe el
`memoria_larga.json` de antes (lista de textos), se importa la primera vez.
"""
import json
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path

ARCHIVO = "memoria_larga.db"
JSON_VIEJO = "memoria_larga.json"
MAX_EN_PROMPT = 10
_LOCK = threading.Lock()     # el guardado automático corre en otro hilo

# Palabras que no sirven para buscar (artículos, pronombres, verbos comodín).
_VACIAS = set("""
a al algo ahora ante antes asi aun bien como con contra cual cuales cuando de del desde donde dos e el
ella ellas ellos en entre era eres es esa ese eso esta este esto estoy fue ha hace hay la las le les lo
los me mi mis muy mas nada ni no nos o otra otro para pero poco por porque que quien se sea ser si sin
sobre son su sus tambien te tengo ti tiene todo tu tus un una uno unos y ya yo oye dime sabes puedes
quiero hola gracias bueno vale eh
""".split())


def _fold(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _conectar(ruta):
    con = sqlite3.connect(str(ruta), timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS hechos (id INTEGER PRIMARY KEY, texto TEXT NOT NULL UNIQUE, "
                "origen TEXT NOT NULL DEFAULT 'pedido', creado REAL NOT NULL)")
    # J01: tipo, alcance, sesión y caducidad (las bases anteriores se migran con valores neutros: personal, global).
    columnas = {f[1] for f in con.execute("PRAGMA table_info(hechos)")}
    migrada = "tipo" not in columnas
    for nombre, definicion in (("tipo", "TEXT NOT NULL DEFAULT 'personal'"), ("alcance", "TEXT NOT NULL DEFAULT 'global'"),
                               ("sesion", "TEXT"), ("caduca", "REAL"), ("procedencia", "TEXT"),
                               ("actualizado", "REAL"), ("reemplazado_por", "INTEGER")):   # J05.b
        if nombre not in columnas:
            con.execute(f"ALTER TABLE hechos ADD COLUMN {nombre} {definicion}")
    from core.memoria_semantica import preparar_tabla      # J05: vectores junto al recuerdo; se borran con él
    preparar_tabla(con)
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS hechos_fts USING fts5(texto, content='hechos', "
                "content_rowid='id', tokenize='unicode61 remove_diacritics 2')")
    if migrada:                                   # base anterior: indexar lo que ya había
        con.execute("INSERT INTO hechos_fts(hechos_fts) VALUES ('rebuild')")
    con.execute("CREATE TRIGGER IF NOT EXISTS hechos_ai AFTER INSERT ON hechos BEGIN "
                "INSERT INTO hechos_fts(rowid, texto) VALUES (new.id, new.texto); END")
    con.execute("CREATE TRIGGER IF NOT EXISTS hechos_ad AFTER DELETE ON hechos BEGIN "
                "INSERT INTO hechos_fts(hechos_fts, rowid, texto) VALUES ('delete', old.id, old.texto); END")
    return con


def _importar_json(con, ruta):
    viejo = Path(ruta).with_name(JSON_VIEJO)
    if Path(ruta).name != ARCHIVO or not viejo.exists():
        return
    if con.execute("SELECT COUNT(*) FROM hechos").fetchone()[0]:
        return
    try:
        datos = [d for d in json.loads(viejo.read_text(encoding="utf-8")) if isinstance(d, str)]
    except (OSError, ValueError):
        return
    for d in datos:
        con.execute("INSERT OR IGNORE INTO hechos(texto, origen, creado) VALUES (?, 'pedido', ?)",
                    (d, time.time()))


def _con(ruta):
    """Conexión lista. Si el archivo no es una base SQLite (roto), se aparta a `.roto` y se empieza
    otra vacía: perder la memoria es mejor que dejar al agente sin responder."""
    try:
        con = _conectar(ruta)
    except sqlite3.DatabaseError:
        Path(ruta).replace(Path(str(ruta) + ".roto"))
        print(f"[MEMORIA] {ruta} no era una base SQLite; lo aparté como {ruta}.roto.", flush=True)
        con = _conectar(ruta)
    _importar_json(con, ruta)
    return con


PROCEDENCIAS = {"pedido": "dicho por el usuario (voz)", "auto": "inferido de una frase del usuario"}


def recordar(dato, ruta=ARCHIVO, origen="pedido", procedencia=None):
    """Guarda `dato` (si no estaba). Devuelve True si era nuevo. J02: todo recuerdo nuevo lleva su procedencia
    (por el origen, o la dada), así no nace como «desconocida»."""
    dato = (dato or "").strip().rstrip(".").strip()
    if not dato:
        return False
    with _LOCK, _con(ruta) as con:
        cur = con.execute("INSERT OR IGNORE INTO hechos(texto, origen, creado, procedencia) VALUES (?, ?, ?, ?)",
                          (dato, origen, time.time(), procedencia or PROCEDENCIAS.get(origen)))
        nuevo = cur.rowcount > 0
    if nuevo and _SEMANTICO is not None and str(_SEMANTICO.ruta) == str(ruta):
        _SEMANTICO.notificar()                      # J05: su vector se calcula en segundo plano
    return nuevo


def listar(ruta=ARCHIVO, origen=None):
    with _LOCK, _con(ruta) as con:
        if origen:
            filas = con.execute("SELECT texto FROM hechos WHERE origen = ? AND reemplazado_por IS NULL ORDER BY id", (origen,))
        else:
            filas = con.execute("SELECT texto FROM hechos WHERE reemplazado_por IS NULL ORDER BY id")
        return [f[0] for f in filas]


def olvidar(texto, ruta=ARCHIVO):
    """Borra los datos que contengan `texto` (sin distinguir mayúsculas ni tildes). Devuelve cuántos."""
    buscado = _fold(texto.strip())
    if not buscado:
        return 0
    with _LOCK, _con(ruta) as con:
        ids = [i for i, t in con.execute("SELECT id, texto FROM hechos") if buscado in _fold(t)]
        for i in ids:
            con.execute("DELETE FROM hechos WHERE id = ?", (i,))
        return len(ids)


def palabras_clave(texto):
    return [p for p in re.findall(r"\w+", _fold(texto)) if len(p) > 2 and p not in _VACIAS]


_SEMANTICO = None      # J05: el `Indice` activo (o None = solo FTS5)


def usar_semantica(indice):
    global _SEMANTICO
    _SEMANTICO = indice


def buscar(texto, n=3, ruta=ARCHIVO, *, sesion=None, ahora=None):
    """Los `n` datos que más tienen que ver con `texto`. Con un índice semántico activo para ESTA base, por
    significado (J05); si no está disponible o no hay vectores todavía, FTS5 (bm25), como siempre."""
    indice = _SEMANTICO
    if indice is not None and str(indice.ruta) == str(ruta) and Path(ruta).exists():
        try:
            r = indice.buscar(texto, n, sesion=sesion, ahora=ahora)
        except Exception as exc:
            print(f"[MEMORIA] Búsqueda semántica falló ({type(exc).__name__}); uso FTS5.", flush=True)
            r = None
        if r:
            return r
    return buscar_fts5(texto, n, ruta, sesion=sesion, ahora=ahora)


def buscar_fts5(texto, n=3, ruta=ARCHIVO, *, sesion=None, ahora=None):
    """Los `n` datos que más tienen que ver con `texto` (ranking bm25 de FTS5), o []. Solo datos vigentes y
    visibles: los de alcance «sesión» únicamente para su sesión; los caducados no salen (J01)."""
    claves = palabras_clave(texto)
    if not claves or n <= 0 or not Path(ruta).exists():
        return []
    consulta = " OR ".join(f'"{p}"*' for p in dict.fromkeys(claves))
    with _LOCK, _con(ruta) as con:
        try:
            filas = con.execute("SELECT h.texto FROM hechos_fts JOIN hechos h ON h.id = hechos_fts.rowid "
                                "WHERE hechos_fts MATCH ? AND (h.caduca IS NULL OR h.caduca > ?) AND h.reemplazado_por IS NULL "
                                "AND (h.alcance = 'global' OR h.sesion = ?) AND h.tipo != 'operativa' "
                                "ORDER BY bm25(hechos_fts) LIMIT ?",
                                (consulta, ahora if ahora is not None else time.time(), sesion, n))
            return [f[0] for f in filas]
        except sqlite3.OperationalError:
            return []


def con_recuerdos(texto, recuerdos):
    """El mensaje del usuario con los datos que vienen al caso, para el LLM (no se guarda así)."""
    if not recuerdos:
        return texto
    nota = " Si dos se contradicen, vale el más reciente." if any("(dicho en " in r for r in recuerdos) else ""
    return f"{texto}\n\n(Cosas que te he contado antes, úsalas solo si vienen al caso: {'; '.join(recuerdos)}.{nota})"


def con_fechas(recuerdos, ruta=ARCHIVO, hoy=None):
    """J05.b: con dos o más recuerdos, el más reciente primero y cada uno con su fecha, para que el LLM sepa cuál
    manda si se contradicen. Con uno solo (o sin fechas) no cambia nada."""
    if len(recuerdos) < 2 or not Path(ruta).exists():
        return list(recuerdos)
    with _LOCK, _con(ruta) as con:
        fechas = dict(con.execute("SELECT texto, COALESCE(actualizado, creado) FROM hechos WHERE texto IN (%s)"
                                  % ",".join("?" * len(recuerdos)), list(recuerdos)))
    if len(fechas) < 2:
        return list(recuerdos)
    meses = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")

    def marca(t):
        d = time.localtime(fechas[t])
        return f"{t} (dicho en {meses[d.tm_mon - 1]} {d.tm_year})"
    orden = sorted((t for t in recuerdos if t in fechas), key=lambda t: -fechas[t])
    return [marca(t) for t in orden] + [t for t in recuerdos if t not in fechas]


def para_prompt(ruta=ARCHIVO):
    """Una línea compacta con los últimos datos pedidos, o '' si no hay (va al system prompt al arrancar)."""
    if not Path(ruta).exists() and not Path(ruta).with_name(JSON_VIEJO).exists():
        return ""
    datos = listar(ruta, origen="pedido")[-MAX_EN_PROMPT:]
    return ("Things the user asked you to remember: " + "; ".join(datos) + ".") if datos else ""


def intereses(ruta=ARCHIVO, limite=3):
    """Temas de gustos afirmados por la persona, recientes primero, solo para charla."""
    if limite <= 0 or not Path(ruta).exists():
        return []
    temas, vistos = [], set()
    for hecho in reversed(listar(ruta)):
        m = re.fullmatch(r"(?:(?:no )?(?:me|le) (?:gustan?|encantan?|interesan?)|prefiero|prefiere) "
                         r"(?:mucho )?([\w áéíóúñü-]{2,65})[.!]?", hecho.strip(), re.I)
        if not m:
            continue
        tema = m[1].strip()
        clave = _fold(tema)
        if clave in vistos or re.search(r"\b(?:pero|aunque|porque|excepto|salvo|ahora|ya no)\b", clave):
            continue
        vistos.add(clave)
        if not _fold(hecho.strip()).startswith("no "):
            temas.append(tema)
        if len(temas) == limite:
            break
    return temas
