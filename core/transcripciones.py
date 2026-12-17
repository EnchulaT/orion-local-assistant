"""C13: corrección manual de transcripciones, ligada al ID del turno y a una versión.

El ID de un turno es la huella de su fecha + texto original (la bitácora no guarda IDs). Cada corrección crea
una versión nueva (1, 2, …) y se rechaza si quien la manda partió de una versión vieja (dos pestañas editando).
Corregir NO incorpora nada a ningún corpus: un ejemplo solo pasa a ser material de ENTRENAMIENTO si el usuario
lo marca expresamente (`marcar_entrenamiento`), y jamás de EVALUACIÓN (la evaluación se arma con grabaciones
propias, no con lo que el modelo ya falló y alguien arregló después).
"""
import hashlib
import sqlite3
import time

ARCHIVO = "transcripciones_corregidas.db"


class VersionVieja(ValueError):
    pass


def id_turno(turno):
    base = f"{turno.get('fecha', '')}|{turno.get('texto', '')}"
    return hashlib.sha1(base.encode()).hexdigest()[:12]


def _con(ruta):
    con = sqlite3.connect(str(ruta), timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS correcciones (turno TEXT NOT NULL, version INTEGER NOT NULL, original TEXT NOT NULL, "
                "corregido TEXT NOT NULL, cuando REAL NOT NULL, PRIMARY KEY (turno, version))")
    con.execute("CREATE TABLE IF NOT EXISTS entrenamiento (turno TEXT PRIMARY KEY, cuando REAL NOT NULL)")
    return con


def actual(turno_id, ruta=ARCHIVO):
    """(version, texto_corregido) de la última corrección, o (0, None)."""
    with _con(ruta) as con:
        f = con.execute("SELECT version, corregido FROM correcciones WHERE turno = ? ORDER BY version DESC LIMIT 1", (turno_id,)).fetchone()
        return (f[0], f[1]) if f else (0, None)


def corregir(turno_id, original, texto, version_base, ruta=ARCHIVO, ahora=None):
    """Guarda `texto` como versión `version_base + 1`. VersionVieja si ya hay una más nueva; ValueError si queda vacío."""
    nuevo = " ".join((texto or "").split())
    if not nuevo:
        raise ValueError("la transcripción no puede quedar vacía")
    with _con(ruta) as con:
        v, _ = (lambda f: (f[0], f[1]) if f else (0, None))(
            con.execute("SELECT version, corregido FROM correcciones WHERE turno = ? ORDER BY version DESC LIMIT 1", (turno_id,)).fetchone())
        if v != int(version_base):
            raise VersionVieja(f"hay una versión más nueva ({v}); recarga antes de corregir")
        con.execute("INSERT INTO correcciones(turno, version, original, corregido, cuando) VALUES (?, ?, ?, ?, ?)",
                    (turno_id, v + 1, original, nuevo, time.time() if ahora is None else ahora))
        return v + 1


def historial(turno_id, ruta=ARCHIVO):
    with _con(ruta) as con:
        return [{"version": v, "original": o, "corregido": c, "cuando": t} for v, o, c, t in
                con.execute("SELECT version, original, corregido, cuando FROM correcciones WHERE turno = ? ORDER BY version", (turno_id,))]


def marcar_entrenamiento(turno_id, ruta=ARCHIVO, ahora=None):
    """Decisión EXPLÍCITA del usuario: este turno corregido puede usarse para entrenar. Nunca para evaluar."""
    if actual(turno_id, ruta)[0] == 0:
        raise KeyError(turno_id)
    with _con(ruta) as con:
        con.execute("INSERT OR IGNORE INTO entrenamiento VALUES (?, ?)", (turno_id, time.time() if ahora is None else ahora))


def para_entrenamiento(ruta=ARCHIVO):
    """[(turno, original, corregido)] SOLO de lo marcado a mano, con la última versión."""
    with _con(ruta) as con:
        return [(t, o, c) for t, in con.execute("SELECT turno FROM entrenamiento ORDER BY cuando")
                for o, c in [con.execute("SELECT original, corregido FROM correcciones WHERE turno = ? ORDER BY version DESC LIMIT 1", (t,)).fetchone()]]


def para_evaluacion(ruta=ARCHIVO):
    """Siempre vacío por diseño: lo corregido a mano nunca entra a la evaluación independiente."""
    return []
