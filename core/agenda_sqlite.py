"""Agenda en SQLite con las mismas operaciones que core.recordatorios.Almacen (D08).

`abrir_almacen` elige por la extensión y, la primera vez, importa el JSON hermano (D09), que no se
toca. Para volver a JSON: `exportar_json`. Cada recordatorio se guarda como
JSON (los campos varían) y su id es la clave. Cada escritura es una transacción: o entra entera o no
entra. El esquema lleva versión en `PRAGMA user_version`; una base más nueva que el código no se toca.
"""
import contextlib
import datetime as dt
import json
import os
import sqlite3

from core.recordatorios import Almacen, Recordatorio, registro_nuevo

VERSION = 1


def _texto(datos):
    return json.dumps(datos, ensure_ascii=False, default=str)


class AlmacenSQLite(Almacen):
    """Seguro entre hilos y procesos: una conexión por operación y bloqueo de escritura de SQLite."""

    def __init__(self, ruta):
        self.ruta = ruta
        with self._transaccion() as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version > VERSION:
                raise RuntimeError(f"{ruta} usa el esquema {version}; este código entiende hasta el {VERSION}.")
            con.execute("CREATE TABLE IF NOT EXISTS recordatorios (orden INTEGER PRIMARY KEY, "
                        "id TEXT NOT NULL UNIQUE, datos TEXT NOT NULL)")
            con.execute("CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT)")
            con.execute("CREATE TABLE IF NOT EXISTS cambios (orden INTEGER PRIMARY KEY, id TEXT NOT NULL, "
                        "cuando TEXT NOT NULL, motivo TEXT NOT NULL, antes TEXT, despues TEXT NOT NULL)")
            con.execute(f"PRAGMA user_version={VERSION}")

    @contextlib.contextmanager
    def _transaccion(self):
        con = sqlite3.connect(self.ruta, timeout=10, isolation_level=None)
        try:
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            con.execute("COMMIT")
        finally:
            con.close()

    def _filas(self):
        con = sqlite3.connect(self.ruta, timeout=10)
        try:
            return [json.loads(d) for (d,) in con.execute("SELECT datos FROM recordatorios ORDER BY orden")]
        finally:
            con.close()

    def _anotar(self, con, ident, motivo, antes, despues):
        """En la misma transacción que el cambio: o quedan los dos o ninguno. `antes`/`despues` en JSON."""
        con.execute("INSERT INTO cambios (id, cuando, motivo, antes, despues) VALUES (?, ?, ?, ?, ?)",
                    (ident, dt.datetime.now().isoformat(timespec="seconds"), motivo, antes, despues))

    def historial(self, ident):
        con = sqlite3.connect(self.ruta, timeout=10)
        try:
            filas = con.execute("SELECT cuando, motivo, antes, despues FROM cambios WHERE id=? ORDER BY orden",
                                (ident,)).fetchall()
        finally:
            con.close()
        return [{"cuando": c, "motivo": m, "antes": a and json.loads(a), "despues": json.loads(d)}
                for c, m, a, d in filas]

    def _cambiar(self, ident, motivo, cambio):
        """Aplica cambio(dict) → bool al recordatorio `ident` dentro de una transacción."""
        with self._transaccion() as con:
            fila = con.execute("SELECT datos FROM recordatorios WHERE id=?", (ident,)).fetchone()
            if fila is None:
                return False
            datos = json.loads(fila[0])
            if not cambio(datos):
                return False
            despues = _texto(datos)
            if json.loads(despues) != json.loads(fila[0]):
                con.execute("UPDATE recordatorios SET datos=? WHERE id=?", (despues, ident))
                self._anotar(con, ident, motivo, fila[0], despues)
            return True

    def agregar(self, r, ahora=None, literal=None):
        nuevo = registro_nuevo(r, ahora, literal)
        with self._transaccion() as con:
            datos = _texto(nuevo)
            con.execute("INSERT INTO recordatorios (id, datos) VALUES (?, ?)", (nuevo["id"], datos))
            self._anotar(con, nuevo["id"], "creado", None, datos)
        return Recordatorio(nuevo)

    def agregar_siguiente(self, r, ahora=None):
        """R06: una sola transacción (BEGIN IMMEDIATE) comprueba y añade; sirve entre hilos y procesos."""
        serie, cuando = r.get("serie"), r.cuando.isoformat(timespec="minutes")
        nuevo = registro_nuevo(r, ahora)
        with self._transaccion() as con:
            for (d,) in con.execute("SELECT datos FROM recordatorios"):
                x = json.loads(d)
                if (x.get("serie") or x["id"]) == serie and x.get("cuando") == cuando:
                    return None
            datos = _texto(nuevo)
            con.execute("INSERT INTO recordatorios (id, datos) VALUES (?, ?)", (nuevo["id"], datos))
            self._anotar(con, nuevo["id"], "creado", None, datos)
        return Recordatorio(nuevo)

    # R05: lo que el usuario puede editar. Cada edición sube `rev`; un recibo de voz de una versión anterior
    # (el aviso que sonaba cuando se editó) ya no marca nada.
    EDITABLES = frozenset({"texto", "cuando", "app", "al_volver", "al_hablar", "repite"})

    def marcar(self, ident, motivo=None, **campos):
        def cambio(r):
            r.update(campos)
            if self.EDITABLES & campos.keys():
                r["rev"] = int(r.get("rev") or 0) + 1
            return True
        self._cambiar(ident, motivo or "marcado: " + ", ".join(sorted(campos)), cambio)

    def resumir(self, ident, anterior, nota):
        def cambio(r):
            if r["hecho"] or r["texto"] != anterior or nota == anterior:
                return False
            r.update(texto=nota, original=anterior)
            return True
        return self._cambiar(ident, "resumido", cambio)

    def resumen_hecho_hoy(self, hoy):
        con = sqlite3.connect(self.ruta, timeout=10)
        try:
            fila = con.execute("SELECT valor FROM ajustes WHERE clave='ultimo_resumen'").fetchone()
        finally:
            con.close()
        return bool(fila) and fila[0] == hoy.isoformat()

    def marcar_resumen(self, hoy):
        with self._transaccion() as con:
            con.execute("INSERT OR REPLACE INTO ajustes VALUES ('ultimo_resumen', ?)", (hoy.isoformat(),))


def importar_json(origen, almacen):
    """Copia el JSON a la base en una sola transacción, con el id como clave de origen: lo que ya está
    no se pisa (puede haber cambiado después). El JSON solo se lee."""
    with open(origen, encoding="utf-8") as f:
        datos = json.load(f)
    registros = datos["recordatorios"]
    with almacen._transaccion() as con:
        nuevos = 0
        for r in registros:
            fila = _texto(r)
            if con.execute("INSERT OR IGNORE INTO recordatorios (id, datos) VALUES (?, ?)",
                           (r["id"], fila)).rowcount:
                almacen._anotar(con, r["id"], "importado", None, fila)
                nuevos += 1
        if datos.get("ultimo_resumen"):
            con.execute("INSERT OR IGNORE INTO ajustes VALUES ('ultimo_resumen', ?)", (datos["ultimo_resumen"],))
        con.execute("INSERT OR IGNORE INTO ajustes VALUES ('importado_de', ?)", (os.path.basename(origen),))
    return {"total": len(registros), "nuevos": nuevos, "ya_estaban": len(registros) - nuevos}


def exportar_json(almacen, destino):
    """El camino de vuelta: todo lo de la base en el formato de Almacen. No pisa un archivo que exista."""
    con = sqlite3.connect(almacen.ruta, timeout=10)
    try:
        fila = con.execute("SELECT valor FROM ajustes WHERE clave='ultimo_resumen'").fetchone()
    finally:
        con.close()
    with open(destino, "x", encoding="utf-8") as f:
        json.dump({"recordatorios": almacen._filas(), "ultimo_resumen": fila and fila[0]}, f,
                  ensure_ascii=False, indent=2)


def abrir_almacen(ruta):
    """El almacén que corresponde a `ruta`: *.db es SQLite (importa el .json hermano si falta), lo
    demás es el JSON de siempre."""
    if not ruta.endswith(".db"):
        return Almacen(ruta)
    almacen = AlmacenSQLite(ruta)
    origen = ruta[:-3] + ".json"
    with almacen._transaccion() as con:
        importado = con.execute("SELECT 1 FROM ajustes WHERE clave='importado_de'").fetchone()
    if not importado and os.path.exists(origen):
        r = importar_json(origen, almacen)
        print(f"[RECORDATORIOS] Importados {r['nuevos']} de {origen} a {ruta}; el JSON queda intacto.", flush=True)
    return almacen
