"""J06: preferencias y rutinas. Orión PROPONE lo que observa; solo lo que el usuario CONFIRMA se usa.

Estados de una preferencia (clave → valor):
  propuesta   observada o inferida; nunca se aplica ni se dice como un hecho
  confirmada  el usuario dijo que sí; es la única que `vigentes()` devuelve
  rechazada   el usuario dijo que no; no se vuelve a proponer el mismo valor
  en_conflicto una propuesta nueva contradice a una confirmada: se pregunta, no se pisa

Rutinas: `observar(accion, ahora)` cuenta cuántos DÍAS distintos se repite una acción a la misma franja horaria;
con `min_dias` coincidencias se propone una rutina (todavía propuesta, no confirmada).
Todo local, SQLite, ruta por parámetro.
"""
import sqlite3
import time
from datetime import datetime

ARCHIVO = "preferencias.db"
ESTADOS = ("propuesta", "confirmada", "rechazada", "en_conflicto")
FRANJAS = (("madrugada", 0, 6), ("mañana", 6, 12), ("tarde", 12, 19), ("noche", 19, 24))


def _con(ruta):
    con = sqlite3.connect(str(ruta), timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS preferencias (id INTEGER PRIMARY KEY, clave TEXT NOT NULL, valor TEXT NOT NULL, "
                "estado TEXT NOT NULL, evidencia TEXT, creada REAL NOT NULL, resuelta REAL, UNIQUE(clave, valor))")
    con.execute("CREATE TABLE IF NOT EXISTS observaciones (accion TEXT NOT NULL, franja TEXT NOT NULL, dia TEXT NOT NULL, "
                "PRIMARY KEY (accion, franja, dia))")
    return con


def _fila(f):
    return dict(zip(("id", "clave", "valor", "estado", "evidencia", "creada", "resuelta"), f))


def _todas(con, where="", args=()):
    return [_fila(f) for f in con.execute("SELECT id, clave, valor, estado, evidencia, creada, resuelta FROM preferencias "
                                          + where + " ORDER BY id", args)]


def proponer(clave, valor, evidencia="", ruta=ARCHIVO, ahora=None):
    """Registra una propuesta. → la preferencia. Si ya fue rechazada no revive; si contradice a una confirmada
    de la misma clave queda «en_conflicto» (hay que preguntar); si ya existe, la devuelve tal cual."""
    ahora = time.time() if ahora is None else ahora
    clave, valor = clave.strip().lower(), valor.strip()
    with _con(ruta) as con:
        previa = _todas(con, "WHERE clave = ? AND valor = ?", (clave, valor))
        if previa:
            return previa[0]
        hay_confirmada = _todas(con, "WHERE clave = ? AND estado = 'confirmada'", (clave,))
        estado = "en_conflicto" if hay_confirmada else "propuesta"
        con.execute("INSERT INTO preferencias(clave, valor, estado, evidencia, creada) VALUES (?, ?, ?, ?, ?)",
                    (clave, valor, estado, evidencia, ahora))
        return _todas(con, "WHERE clave = ? AND valor = ?", (clave, valor))[0]


def confirmar(ident, ruta=ARCHIVO, ahora=None):
    """El usuario dijo que sí. Si había otra confirmada de la misma clave (contradicción) deja de serlo:
    queda «rechazada» y la nueva manda."""
    ahora = time.time() if ahora is None else ahora
    with _con(ruta) as con:
        [p] = _todas(con, "WHERE id = ?", (ident,)) or [None]
        if p is None:
            raise KeyError(ident)
        con.execute("UPDATE preferencias SET estado = 'rechazada', resuelta = ? WHERE clave = ? AND estado = 'confirmada' AND id != ?",
                    (ahora, p["clave"], ident))
        con.execute("UPDATE preferencias SET estado = 'confirmada', resuelta = ? WHERE id = ?", (ahora, ident))
        return _todas(con, "WHERE id = ?", (ident,))[0]


def rechazar(ident, ruta=ARCHIVO, ahora=None):
    ahora = time.time() if ahora is None else ahora
    with _con(ruta) as con:
        if not _todas(con, "WHERE id = ?", (ident,)):
            raise KeyError(ident)
        con.execute("UPDATE preferencias SET estado = 'rechazada', resuelta = ? WHERE id = ?", (ahora, ident))
        return _todas(con, "WHERE id = ?", (ident,))[0]


def corregir(ident, valor_nuevo, ruta=ARCHIVO, ahora=None):
    """El usuario corrige el valor: la anterior se descarta y el valor nuevo nace CONFIRMADO (lo dijo él)."""
    ahora = time.time() if ahora is None else ahora
    with _con(ruta) as con:
        [p] = _todas(con, "WHERE id = ?", (ident,)) or [None]
        if p is None:
            raise KeyError(ident)
        con.execute("UPDATE preferencias SET estado = 'rechazada', resuelta = ? WHERE id = ?", (ahora, ident))
        con.execute("UPDATE preferencias SET estado = 'rechazada', resuelta = ? WHERE clave = ? AND estado = 'confirmada'",
                    (ahora, p["clave"]))
        con.execute("INSERT INTO preferencias(clave, valor, estado, evidencia, creada, resuelta) VALUES (?, ?, 'confirmada', ?, ?, ?) "
                    "ON CONFLICT(clave, valor) DO UPDATE SET estado = 'confirmada', resuelta = excluded.resuelta",
                    (p["clave"], valor_nuevo.strip(), "corrección del usuario", ahora, ahora))
        return _todas(con, "WHERE clave = ? AND valor = ?", (p["clave"], valor_nuevo.strip()))[0]


def vigentes(ruta=ARCHIVO):
    """{clave: valor} de lo CONFIRMADO. Las propuestas no cuentan."""
    with _con(ruta) as con:
        return {p["clave"]: p["valor"] for p in _todas(con, "WHERE estado = 'confirmada'")}


def pendientes(ruta=ARCHIVO):
    """Lo que hay que preguntarle al usuario (propuestas y conflictos)."""
    with _con(ruta) as con:
        return _todas(con, "WHERE estado IN ('propuesta', 'en_conflicto')")


def franja(hora):
    return next(n for n, a, b in FRANJAS if a <= hora < b)


def observar(accion, ahora=None, ruta=ARCHIVO, min_dias=3):
    """Anota que `accion` ocurrió ahora. Si ya pasó en `min_dias` días distintos en la misma franja y no se había
    propuesto, propone la rutina (clave «rutina:<accion>», valor «<franja>»). → la propuesta nueva o None."""
    d = datetime.fromtimestamp(time.time() if ahora is None else ahora)
    accion, f = accion.strip().lower(), franja(d.hour)
    with _con(ruta) as con:
        con.execute("INSERT OR IGNORE INTO observaciones VALUES (?, ?, ?)", (accion, f, d.date().isoformat()))
        dias = con.execute("SELECT COUNT(*) FROM observaciones WHERE accion = ? AND franja = ?", (accion, f)).fetchone()[0]
    if dias < min_dias:
        return None
    with _con(ruta) as con:
        if _todas(con, "WHERE clave = ? AND valor = ?", (f"rutina:{accion}", f)):
            return None
    return proponer(f"rutina:{accion}", f, f"{dias} días distintos, siempre en la {f}", ruta, ahora)
