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
