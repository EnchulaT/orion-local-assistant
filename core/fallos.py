"""J19: fallos recurrentes → propuestas de mejora REVISABLES.

`registrar(componente, error)` guarda el fallo ya DEPURADO (sin rutas personales, correos, números largos, texto
entre comillas del usuario ni secretos), agrupado por causa = componente + tipo de excepción + mensaje
normalizado. `propuestas(min_veces)` crea (una sola vez por causa) una propuesta «pendiente» con ejemplos y una
sugerencia genérica. Una propuesta NUNCA se aplica sola: solo cambia de estado cuando el usuario la marca
(`resolver`), y aplicar el cambio es trabajo aparte (J20/J21).
"""
import hashlib
import re
import sqlite3
import time
from dataclasses import dataclass

ARCHIVO = "fallos.db"
ESTADOS = ("pendiente", "aprobada", "rechazada", "hecha")

_DEPURAR = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<correo>"),
    (re.compile(r"\b(?:sk|pk|ghp|xox[abp]|AKIA)[-_A-Za-z0-9]{12,}\b"), "<secreto>"),
    (re.compile(r"(?i)\b(?:token|clave|password|contrase\w+|api[_-]?key|secret)\s*[=:]\s*\S+"), "<secreto>"),
    (re.compile(r"/(?:home|Users)/\S+"), "<ruta>"),
    (re.compile(r"(?:\d{1,3}\.){3}\d{1,3}"), "<ip>"),
    (re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}"), "<mac>"),
    (re.compile(r"\+?\d[\d\s-]{7,}\d"), "<número>"),
    (re.compile(r"[«“\"'][^»”\"']{6,}[»”\"']"), "<texto>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<dir>"),
    (re.compile(r"\b\d+\b"), "N"),
)


def depurar(texto, largo=200):
    t = str(texto or "")
    for rx, reemplazo in _DEPURAR:
        t = rx.sub(reemplazo, t)
    return re.sub(r"\s+", " ", t).strip()[:largo]


def causa(componente, tipo, mensaje):
    return hashlib.sha1(f"{componente}|{tipo}|{depurar(mensaje)}".encode()).hexdigest()[:12]


def _con(ruta):
    con = sqlite3.connect(str(ruta or ARCHIVO), timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS fallos (id INTEGER PRIMARY KEY, causa TEXT NOT NULL, componente TEXT NOT NULL, "
                "tipo TEXT NOT NULL, mensaje TEXT NOT NULL, cuando REAL NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS propuestas (causa TEXT PRIMARY KEY, componente TEXT NOT NULL, titulo TEXT NOT NULL, "
                "detalle TEXT NOT NULL, veces INTEGER NOT NULL, estado TEXT NOT NULL DEFAULT 'pendiente', creada REAL NOT NULL, "
                "resuelta REAL)")
    return con


def registrar(componente, error, ruta=None, ahora=None):
    """Guarda un fallo (excepción o texto). → el id de causa."""
    tipo = type(error).__name__ if isinstance(error, BaseException) else "Error"
    mensaje = depurar(error)
    c = causa(componente, tipo, mensaje)
    with _con(ruta) as con:
        con.execute("INSERT INTO fallos(causa, componente, tipo, mensaje, cuando) VALUES (?, ?, ?, ?, ?)",
                    (c, componente, tipo, mensaje, time.time() if ahora is None else ahora))
    return c


ACTIVO = True          # lo apaga la clave `fallos_registro` (agent.preparar)


def registrar_seguro(componente, error, ruta=None):
    """`registrar` para los `except` del agente: nunca lanza (llevar la cuenta no puede causar otro fallo) y no
    hace nada con el registro apagado. Solo guarda texto depurado; nada sale de la máquina."""
    try:
        return registrar(componente, error, ruta) if ACTIVO else None
    except Exception:
        return None


@dataclass(frozen=True)
class Propuesta:
    causa: str
    componente: str
    titulo: str
    detalle: str
    veces: int
    estado: str


def propuestas(ruta=None, min_veces=3, ahora=None):
    """Crea las propuestas que falten (causas con `min_veces` o más fallos) y devuelve TODAS, más repetidas primero.
    Las ya existentes solo actualizan su contador: no se reabren ni se duplican."""
    ahora = time.time() if ahora is None else ahora
    with _con(ruta) as con:
        grupos = con.execute("SELECT causa, componente, tipo, mensaje, COUNT(*) FROM fallos GROUP BY causa "
                             "HAVING COUNT(*) >= ?", (min_veces,)).fetchall()
        for c, comp, tipo, msg, n in grupos:
            titulo = f"{comp} falla con {tipo} ({n} veces)"
            detalle = (f"Causa depurada: {msg}\nComponente: {comp}\nTipo: {tipo}\nRepeticiones: {n}\n"
                       "Sugerencia: reproducir con una entrada sintética, escribir la prueba que falla y corregir; "
                       "revisar antes de incorporar (J21).")
            con.execute("INSERT INTO propuestas(causa, componente, titulo, detalle, veces, creada) VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(causa) DO UPDATE SET veces = excluded.veces, "
                        "titulo = CASE WHEN estado = 'pendiente' THEN excluded.titulo ELSE titulo END",
                        (c, comp, titulo, detalle, n, ahora))
        filas = con.execute("SELECT causa, componente, titulo, detalle, veces, estado FROM propuestas "
                            "ORDER BY veces DESC, creada").fetchall()
    return [Propuesta(*f) for f in filas]


def resolver(causa_id, estado, ruta=None, ahora=None):
    """El usuario revisa una propuesta: aprobada, rechazada o hecha. Es el único cambio de estado posible."""
    if estado not in ESTADOS[1:]:
        raise ValueError(f"estado no permitido: {estado}")
    with _con(ruta) as con:
        cur = con.execute("UPDATE propuestas SET estado = ?, resuelta = ? WHERE causa = ?",
                          (estado, time.time() if ahora is None else ahora, causa_id))
        if not cur.rowcount:
            raise KeyError(causa_id)
