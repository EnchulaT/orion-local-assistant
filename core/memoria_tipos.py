"""J01: cuatro tipos de memoria, cada uno con propietario, caducidad y alcance propios.

| tipo           | qué guarda                                  | propietario | caduca  | alcance | va al prompt |
| conversacional | lo dicho en esta charla («hablábamos de…»)  | sesión      | 6 h     | sesión  | sí, solo en su sesión |
| personal       | datos duraderos del usuario («mi gata Luna») | usuario     | nunca   | global  | sí |
| episodica      | cosas que pasaron («el martes fui al médico») | usuario    | 90 días | global  | sí, mientras vigente |
| operativa      | estado interno de Orión (cola, umbrales)    | Orión       | 7 días  | global  | NUNCA (no es para charlar) |

Todo vive en la misma base `memoria_larga.db` (`core/memoria_larga.py`), con las columnas tipo/alcance/sesión/
caduca; `buscar` ya filtra lo caducado, lo de otra sesión y lo operativo. Lógica pura con la ruta por parámetro.
"""
import time
from dataclasses import dataclass

from core import memoria_larga as ml

HORA, DIA = 3600.0, 86400.0


@dataclass(frozen=True)
class TipoMemoria:
    nombre: str
    propietario: str
    ttl_s: float | None          # None: no caduca
    alcance: str                 # sesion | global
    en_prompt: bool


TIPOS = {
    "conversacional": TipoMemoria("conversacional", "sesion", 6 * HORA, "sesion", True),
    "personal": TipoMemoria("personal", "usuario", None, "global", True),
    "episodica": TipoMemoria("episodica", "usuario", 90 * DIA, "global", True),
    "operativa": TipoMemoria("operativa", "orion", 7 * DIA, "global", False),
}


def recordar_tipado(texto, tipo="personal", ruta=ml.ARCHIVO, sesion=None, ahora=None, origen="pedido", procedencia=None):
    """Guarda `texto` con las reglas de su tipo. → True si era nuevo. Un tipo de alcance «sesión» exige `sesion`."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo de memoria desconocido: {tipo}")
    t = TIPOS[tipo]
    if t.alcance == "sesion" and not sesion:
        raise ValueError(f"la memoria {tipo} necesita el id de la sesión")
    dato = (texto or "").strip().rstrip(".").strip()
    if not dato:
        return False
    ahora = time.time() if ahora is None else ahora
    caduca = None if t.ttl_s is None else ahora + t.ttl_s
    with ml._LOCK, ml._con(ruta) as con:
        cur = con.execute("INSERT OR IGNORE INTO hechos(texto, origen, creado, tipo, alcance, sesion, caduca, procedencia) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          (dato, origen, ahora, tipo, t.alcance, sesion if t.alcance == "sesion" else None, caduca,
                           procedencia or None))
        return cur.rowcount > 0


def listar_tipado(tipo=None, ruta=ml.ARCHIVO, sesion=None, ahora=None, incluir_vencidos=False):
    """[(texto, tipo)] visibles para `sesion` (la memoria de otra sesión no aparece)."""
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        filas = con.execute("SELECT texto, tipo, caduca, alcance, sesion FROM hechos ORDER BY id")
        return [(tx, tp) for tx, tp, cad, alc, ses in filas
                if (tipo is None or tp == tipo) and (alc == "global" or ses == sesion)
                and (incluir_vencidos or cad is None or cad > ahora)]


def limpiar_vencidos(ruta=ml.ARCHIVO, ahora=None):
    """Borra lo caducado y la memoria de sesión de sesiones que ya no existen. → cuántos."""
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        return con.execute("DELETE FROM hechos WHERE caduca IS NOT NULL AND caduca <= ?", (ahora,)).rowcount


def olvidar_sesion(sesion, ruta=ml.ARCHIVO):
    """Al cerrar una sesión se va su memoria conversacional."""
    with ml._LOCK, ml._con(ruta) as con:
        return con.execute("DELETE FROM hechos WHERE alcance = 'sesion' AND sesion = ?", (sesion,)).rowcount


# ---- J02: procedencia, fecha y vigencia -------------------------------------------------------------------------------
@dataclass(frozen=True)
class Recuerdo:
    texto: str
    tipo: str
    origen: str                  # pedido | auto
    procedencia: str             # de dónde salió («voz», «tablero», «turno 12»…) o «desconocida»
    creado: float
    caduca: float | None
    estado: str                  # vigente | vencido
    confianza: str               # alta (procedencia conocida) | baja (antiguo sin procedencia)


def detalle(ruta=ml.ARCHIVO, sesion=None, ahora=None, incluir_vencidos=True):
    """Los recuerdos con sus metadatos. Un recuerdo anterior a J02 no tiene procedencia: sale como «desconocida»
    y de confianza baja (no se borra ni se oculta, pero tampoco se trata como dato verificado)."""
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        filas = con.execute("SELECT texto, tipo, origen, procedencia, creado, caduca, alcance, sesion FROM hechos ORDER BY id")
        salida = []
        for tx, tp, org, prc, cre, cad, alc, ses in filas:
            if alc != "global" and ses != sesion:
                continue
            vencido = cad is not None and cad <= ahora
            if vencido and not incluir_vencidos:
                continue
            salida.append(Recuerdo(tx, tp, org, prc or "desconocida", cre, cad, "vencido" if vencido else "vigente",
                                   "alta" if prc else "baja"))
        return salida


def renovar(texto, ruta=ml.ARCHIVO, ahora=None):
    """Extiende la vigencia de un recuerdo según su tipo (o la quita, si el tipo no caduca). → True si existía."""
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        fila = con.execute("SELECT id, tipo FROM hechos WHERE texto = ?", (texto.strip(),)).fetchone()
        if not fila:
            return False
        ttl = TIPOS.get(fila[1], TIPOS["personal"]).ttl_s
        con.execute("UPDATE hechos SET caduca = ? WHERE id = ?", (None if ttl is None else ahora + ttl, fila[0]))
        return True


# ---- J03: corrección y revisión desde el tablero --------------------------------------------------------------------------
def _preparar_historial(con):
    con.execute("CREATE TABLE IF NOT EXISTS historial_memoria (id INTEGER PRIMARY KEY, hecho_id INTEGER NOT NULL, "
                "accion TEXT NOT NULL, antes TEXT, despues TEXT, autor TEXT NOT NULL, cuando REAL NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS memoria_meta (clave TEXT PRIMARY KEY, valor INTEGER NOT NULL)")


def _subir_version(con):
    con.execute("INSERT INTO memoria_meta(clave, valor) VALUES ('version', 1) "
                "ON CONFLICT(clave) DO UPDATE SET valor = valor + 1")


def version(ruta=ml.ARCHIVO):
    """Contador que sube con cada corrección: quien guarde una copia de los recuerdos (caché) la compara con este
    número y la descarta si cambió."""
    with ml._LOCK, ml._con(ruta) as con:
        _preparar_historial(con)
        f = con.execute("SELECT valor FROM memoria_meta WHERE clave = 'version'").fetchone()
        return f[0] if f else 0


def revisables(ruta=ml.ARCHIVO, ahora=None):
    """Lista para el tablero: [{id, texto, tipo, procedencia, estado, confianza}]."""
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        filas = con.execute("SELECT id, texto, tipo, procedencia, caduca, alcance FROM hechos ORDER BY id").fetchall()
    return [{"id": i, "texto": t, "tipo": tp, "procedencia": pr or "desconocida",
             "estado": "vencido" if cad is not None and cad <= ahora else "vigente",
             "confianza": "alta" if pr else "baja"} for i, t, tp, pr, cad, alc in filas if alc == "global"]


def corregir(hecho_id, texto_nuevo, ruta=ml.ARCHIVO, autor="tablero", ahora=None):
    """Cambia el texto de un recuerdo, deja constancia (antes/después/autor/cuándo), reindexa y sube la versión.
    → True si cambió. ValueError si el texto queda vacío o ya existe otro igual."""
    nuevo = (texto_nuevo or "").strip().rstrip(".").strip()
    if not nuevo:
        raise ValueError("el recuerdo no puede quedar vacío")
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        _preparar_historial(con)
        fila = con.execute("SELECT texto FROM hechos WHERE id = ?", (hecho_id,)).fetchone()
        if not fila:
            raise KeyError(hecho_id)
        if fila[0] == nuevo:
            return False
        if con.execute("SELECT 1 FROM hechos WHERE texto = ? AND id != ?", (nuevo, hecho_id)).fetchone():
            raise ValueError("ya existe un recuerdo con ese texto")
        con.execute("INSERT INTO hechos_fts(hechos_fts, rowid, texto) VALUES ('delete', ?, ?)", (hecho_id, fila[0]))
        con.execute("UPDATE hechos SET texto = ?, procedencia = ? WHERE id = ?", (nuevo, f"corregido por {autor}", hecho_id))
        con.execute("INSERT INTO hechos_fts(rowid, texto) VALUES (?, ?)", (hecho_id, nuevo))
        try:                                                    # J05: el vector del texto viejo se invalida en la misma transacción
            con.execute("DELETE FROM vectores WHERE id = ?", (hecho_id,))
        except Exception:                                       # sin índice semántico no existe la tabla
            pass
        con.execute("INSERT INTO historial_memoria(hecho_id, accion, antes, despues, autor, cuando) VALUES (?, 'corregir', ?, ?, ?, ?)",
                    (hecho_id, fila[0], nuevo, autor, ahora))
        _subir_version(con)
    if ml._SEMANTICO is not None and str(ml._SEMANTICO.ruta) == str(ruta):
        ml._SEMANTICO.notificar()                       # J05: se vuelve a vectorizar en segundo plano
    return True


def reemplazar(hecho_id, texto_nuevo, ruta=ml.ARCHIVO, autor="voz", ahora=None):
    """J05.b: «ya no trabajo allí, ahora soy independiente». El recuerdo anterior se CONSERVA (historial, tablero) pero
    deja de salir en las búsquedas; el nuevo hereda tipo y alcance y apunta a lo que sustituye. → id del nuevo.
    ValueError si el texto queda vacío o es igual; KeyError si no existe o ya estaba reemplazado."""
    nuevo = (texto_nuevo or "").strip().rstrip(".").strip()
    if not nuevo:
        raise ValueError("el recuerdo no puede quedar vacío")
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        _preparar_historial(con)
        fila = con.execute("SELECT texto, tipo, alcance, sesion, origen FROM hechos WHERE id = ? AND reemplazado_por IS NULL",
                           (hecho_id,)).fetchone()
        if not fila:
            raise KeyError(hecho_id)
        if fila[0] == nuevo:
            raise ValueError("el recuerdo nuevo es igual al anterior")
        if con.execute("SELECT 1 FROM hechos WHERE texto = ?", (nuevo,)).fetchone():
            raise ValueError("ya existe un recuerdo con ese texto")
        ttl = TIPOS.get(fila[1], TIPOS["personal"]).ttl_s
        nuevo_id = con.execute("INSERT INTO hechos(texto, origen, creado, tipo, alcance, sesion, caduca, procedencia, actualizado) "
                               "VALUES (?,?,?,?,?,?,?,?,?)",
                               (nuevo, fila[4], ahora, fila[1], fila[2], fila[3], None if ttl is None else ahora + ttl,
                                f"reemplaza al recuerdo {hecho_id} ({autor})", ahora)).lastrowid
        con.execute("UPDATE hechos SET reemplazado_por = ?, actualizado = ? WHERE id = ?", (nuevo_id, ahora, hecho_id))
        con.execute("INSERT INTO historial_memoria(hecho_id, accion, antes, despues, autor, cuando) VALUES (?, 'reemplazar', ?, ?, ?, ?)",
                    (hecho_id, fila[0], nuevo, autor, ahora))
        _subir_version(con)
    if ml._SEMANTICO is not None and str(ml._SEMANTICO.ruta) == str(ruta):
        ml._SEMANTICO.notificar()
    return nuevo_id


def posibles_contradicciones(texto, ruta=ml.ARCHIVO, umbral=0.55, sesion=None):
    """J05.b: recuerdos vigentes muy parecidos a `texto` [(id, texto, similitud)], para PREGUNTAR antes de reemplazar
    (nunca se sustituye solo). [] si no hay índice semántico o no está listo."""
    ind = ml._SEMANTICO
    if ind is None or str(ind.ruta) != str(ruta):
        return []
    try:
        return ind.parecidos(texto, umbral=umbral, sesion=sesion) or []
    except Exception:
        return []


def borrar(hecho_id, ruta=ml.ARCHIVO, autor="tablero", ahora=None):
    """Elimina un recuerdo dejando constancia de lo que decía."""
    ahora = time.time() if ahora is None else ahora
    with ml._LOCK, ml._con(ruta) as con:
        _preparar_historial(con)
        fila = con.execute("SELECT texto FROM hechos WHERE id = ?", (hecho_id,)).fetchone()
        if not fila:
            return False
        con.execute("DELETE FROM hechos WHERE id = ?", (hecho_id,))
        con.execute("INSERT INTO historial_memoria(hecho_id, accion, antes, despues, autor, cuando) VALUES (?, 'borrar', ?, NULL, ?, ?)",
                    (hecho_id, fila[0], autor, ahora))
        _subir_version(con)
        return True


def historial(ruta=ml.ARCHIVO, hecho_id=None):
    with ml._LOCK, ml._con(ruta) as con:
        _preparar_historial(con)
        q = "SELECT hecho_id, accion, antes, despues, autor, cuando FROM historial_memoria"
        filas = con.execute(q + (" WHERE hecho_id = ?" if hecho_id else "") + " ORDER BY id", (hecho_id,) if hecho_id else ())
        return [dict(zip(("hecho_id", "accion", "antes", "despues", "autor", "cuando"), f)) for f in filas]
