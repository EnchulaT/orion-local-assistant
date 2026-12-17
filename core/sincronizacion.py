"""J18: sincronizar pendientes y encargos entre dispositivos por ID y versión, sin duplicar tareas ni efectos.

Modelo (el portátil es la autoridad; el celular es un cliente):
- Cada elemento (`pendiente`, `encargo`) tiene un ID que crea quien lo origina (uuid, así se puede crear sin red)
  y una VERSIÓN que sube en 1 con cada cambio aceptado.
- Cada operación del cliente lleva un `op_id` único. El servidor guarda el resultado de cada `op_id` aplicado:
  reenviar la misma operación (la respuesta se perdió, se cayó la conexión) devuelve ese mismo resultado y NO
  vuelve a crear ni a ejecutar nada.
- Un cambio lleva la versión en la que se basó (`base`). Si el servidor ya está en otra, hay CONFLICTO: se
  devuelve la copia del servidor (gana el servidor) y el cambio rechazado queda en `conflictos` del cliente
  para que el usuario lo vea; no se pierde en silencio.
- Los efectos (ejecutar un encargo) ocurren solo en el servidor, a través de `al_crear`, una vez por elemento.
"""
import json
import sqlite3
import uuid
from dataclasses import dataclass, field

TIPOS = ("pendiente", "encargo")


def _con(ruta):
    con = sqlite3.connect(str(ruta), timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, tipo TEXT NOT NULL, datos TEXT NOT NULL, "
                "version INTEGER NOT NULL, borrado INTEGER NOT NULL DEFAULT 0, seq INTEGER NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS ops (op_id TEXT PRIMARY KEY, resultado TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor INTEGER NOT NULL)")
    return con


def _fila(f):
    return {"id": f[0], "tipo": f[1], "datos": json.loads(f[2]), "version": f[3], "borrado": bool(f[4]), "seq": f[5]}


def _sig_seq(con):
    con.execute("INSERT INTO meta VALUES ('seq', 1) ON CONFLICT(clave) DO UPDATE SET valor = valor + 1")
    return con.execute("SELECT valor FROM meta WHERE clave = 'seq'").fetchone()[0]


class Servidor:
    def __init__(self, ruta, al_crear=None):
        self.ruta, self.al_crear = ruta, al_crear or (lambda item: None)

    def obtener(self, ident):
        with _con(self.ruta) as con:
            f = con.execute("SELECT id, tipo, datos, version, borrado, seq FROM items WHERE id = ?", (ident,)).fetchone()
            return _fila(f) if f else None

    def cambios_desde(self, seq=0):
        with _con(self.ruta) as con:
            return [_fila(f) for f in con.execute("SELECT id, tipo, datos, version, borrado, seq FROM items WHERE seq > ? ORDER BY seq", (seq,))]

    def aplicar(self, operaciones):
        """Aplica operaciones {op_id, accion: crear|cambiar|borrar, id, tipo?, base?, datos?}. → un resultado por operación."""
        return [self._una(op) for op in operaciones]

    def _una(self, op):
        creado = None
        with _con(self.ruta) as con:
            previo = con.execute("SELECT resultado FROM ops WHERE op_id = ?", (op["op_id"],)).fetchone()
            if previo:
                r = json.loads(previo[0])
                return {**r, "repetida": True}
            r = self._ejecutar(con, op)
            if r["estado"] != "error":
                con.execute("INSERT INTO ops VALUES (?, ?)", (op["op_id"], json.dumps(r, ensure_ascii=False)))
            if r["estado"] == "ok" and op["accion"] == "crear" and not r.get("ya_existia"):
                creado = r["item"]
        if creado is not None:
            self.al_crear(creado)                      # fuera de la transacción y solo la primera vez
        return r

    def _ejecutar(self, con, op):
        accion, ident = op.get("accion"), op.get("id")
        f = con.execute("SELECT id, tipo, datos, version, borrado, seq FROM items WHERE id = ?", (ident,)).fetchone()
        actual = _fila(f) if f else None
        if accion == "crear":
            if op.get("tipo") not in TIPOS or not ident:
                return {"op_id": op["op_id"], "estado": "error", "motivo": "tipo o id inválido"}
            if actual:                                        # mismo id con otro op_id: no se duplica
                return {"op_id": op["op_id"], "estado": "ok", "item": actual, "ya_existia": True}
            con.execute("INSERT INTO items VALUES (?, ?, ?, 1, 0, ?)", (ident, op["tipo"], json.dumps(op.get("datos", {}), ensure_ascii=False), _sig_seq(con)))
            return {"op_id": op["op_id"], "estado": "ok", "item": _fila(con.execute("SELECT id, tipo, datos, version, borrado, seq FROM items WHERE id = ?", (ident,)).fetchone())}
        if actual is None:
            return {"op_id": op["op_id"], "estado": "no_existe", "id": ident}
        if op.get("base") != actual["version"]:
            return {"op_id": op["op_id"], "estado": "conflicto", "item": actual}
        if accion == "cambiar":
            datos = {**actual["datos"], **op.get("datos", {})}
            con.execute("UPDATE items SET datos = ?, version = version + 1, seq = ? WHERE id = ?", (json.dumps(datos, ensure_ascii=False), _sig_seq(con), ident))
        elif accion == "borrar":
            con.execute("UPDATE items SET borrado = 1, version = version + 1, seq = ? WHERE id = ?", (_sig_seq(con), ident))
        else:
            return {"op_id": op["op_id"], "estado": "error", "motivo": "acción desconocida"}
        f = con.execute("SELECT id, tipo, datos, version, borrado, seq FROM items WHERE id = ?", (ident,)).fetchone()
        return {"op_id": op["op_id"], "estado": "ok", "item": _fila(f)}


@dataclass
class Cliente:
    """El lado del celular: copia local, cola de operaciones sin enviar y conflictos para revisar."""
    copia: dict = field(default_factory=dict)          # id → item
    cola: list = field(default_factory=list)
    conflictos: list = field(default_factory=list)     # [{"operacion", "servidor"}]
    ultimo_seq: int = 0

    def crear(self, tipo, datos):
        ident, op_id = uuid.uuid4().hex, uuid.uuid4().hex
        self.cola.append({"op_id": op_id, "accion": "crear", "id": ident, "tipo": tipo, "datos": datos})
        self.copia[ident] = {"id": ident, "tipo": tipo, "datos": dict(datos), "version": 0, "borrado": False, "seq": 0}
        return ident

    def cambiar(self, ident, datos):
        base = self.copia[ident]["version"]
        self.cola.append({"op_id": uuid.uuid4().hex, "accion": "cambiar", "id": ident, "base": base, "datos": datos})
        self.copia[ident]["datos"].update(datos)

    def borrar(self, ident):
        self.cola.append({"op_id": uuid.uuid4().hex, "accion": "borrar", "id": ident, "base": self.copia[ident]["version"]})

    def sincronizar(self, enviar, traer):
        """`enviar(operaciones) -> resultados` y `traer(seq) -> items`. Si el transporte falla (ConnectionError) la
        cola queda INTACTA y se reintenta con los mismos op_id. → cuántas operaciones se confirmaron."""
        confirmadas = 0
        while self.cola:
            lote = self.cola[:20]
            resultados = {r["op_id"]: r for r in enviar(lote)}              # puede lanzar: nada se pierde
            for op in lote:
                r = resultados.get(op["op_id"])
                if r is None:
                    return confirmadas
                self.cola.remove(op)
                confirmadas += 1
                if r["estado"] == "conflicto":
                    self.conflictos.append({"operacion": op, "servidor": r["item"]})
                if "item" in r:
                    self.copia[r["item"]["id"]] = r["item"]
        for item in traer(self.ultimo_seq):
            self.copia[item["id"]] = item
            self.ultimo_seq = max(self.ultimo_seq, item["seq"])
        return confirmadas
