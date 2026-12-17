"""J05: recuperación semántica para la memoria larga, local y con retorno automático a FTS5.

Medido (`benchmarks/results/recuperacion_j05.md`): con EmbeddingGemma 300M las paráfrasis pasan de 1/30 a 23/30
en el primer puesto, el español colombiano de 0/10 a 6/10 y las negaciones de 3/16 a 14/16, sin perder en las
consultas literales. Cuesta ~110 MiB de RAM y ~60 ms por consulta en caliente.

Privacidad: los vectores viven en la MISMA base (`memoria_larga.db`, ignorada por git) y se borran con el recuerdo
(disparador `hechos_ad`; `olvidar` los quita también). El texto jamás sale de la máquina: el único proceso es un
llama-server de embeddings en 127.0.0.1. Nada de esto se activa sin el archivo del modelo.

Fallos: cualquier problema (modelo ausente, servidor que no arranca, consulta lenta, dimensión distinta) devuelve
`None` desde `Indice.buscar` y `memoria_larga.buscar` sigue con FTS5, como antes. Nunca rompe el turno.
"""
import hashlib
import sqlite3
import threading
import time

import numpy as np

PREFIJOS = {"embeddinggemma": ("task: search result | query: ", "title: none | text: "),
            "e5": ("query: ", "passage: "), "bge-m3": ("", "")}
UMBRAL = 0.28          # similitud mínima: deja pasar el 100 % de lo pertinente medido (mín. 0,289) y frena la mayoría de lo ajeno


def prefijos_de(modelo):
    n = str(modelo).lower()
    return next((v for k, v in PREFIJOS.items() if k in n), ("", ""))


def huella(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def huella_modelo(ruta):
    """Identidad del modelo por contenido (nombre + tamaño + hash de sus extremos), no solo por nombre: si se
    reemplaza el archivo por otro del mismo nombre, los vectores viejos dejan de valer."""
    from pathlib import Path
    p = Path(ruta)
    try:
        tam = p.stat().st_size
        h = hashlib.sha256()
        with open(p, "rb") as f:
            h.update(f.read(1 << 16))
            f.seek(max(0, tam - (1 << 16)))
            h.update(f.read(1 << 16))
        return f"{p.name}:{tam}:{h.hexdigest()[:12]}"
    except OSError:
        return p.name


def preparar_tabla(con):
    con.execute("CREATE TABLE IF NOT EXISTS vectores (id INTEGER PRIMARY KEY, modelo TEXT NOT NULL, huella TEXT NOT NULL, "
                "dim INTEGER NOT NULL, vec BLOB NOT NULL)")
    con.execute("CREATE TRIGGER IF NOT EXISTS vectores_ad AFTER DELETE ON hechos BEGIN "
                "DELETE FROM vectores WHERE id = old.id; END")


class EmbebedorLlama:
    """llama-server --embeddings bajo demanda: arranca la primera vez que hace falta (en segundo plano, sin frenar el
    turno) y se apaga solo tras `inactivo_s` sin uso para soltar la RAM."""

    def __init__(self, modelo, servidor, puerto, hilos=4, inactivo_s=300.0, arranque_max_s=60.0):
        self.modelo, self.servidor, self.puerto, self.hilos = str(modelo), servidor, int(puerto), int(hilos)
        self.inactivo_s, self.arranque_max_s = float(inactivo_s), float(arranque_max_s)
        self.proceso, self._ultimo, self._lock = None, 0.0, threading.Lock()
        self._arrancando, self._falla_hasta = False, 0.0
        self.pre_consulta, self.pre_doc = prefijos_de(modelo)

    def _url(self, ruta):
        return f"http://127.0.0.1:{self.puerto}{ruta}"

    def listo(self):
        return self.proceso is not None and self.proceso.poll() is None and self._sano()

    def _sano(self):
        import requests
        try:
            return requests.get(self._url("/health"), timeout=0.5, proxies={"http": None, "https": None}).status_code == 200
        except requests.RequestException:
            return False

    def calentar(self):
        """Arranca en segundo plano si hace falta (idempotente). No bloquea."""
        with self._lock:
            if self._arrancando or time.monotonic() < self._falla_hasta or self.listo():
                return
            self._arrancando = True
        threading.Thread(target=self._arrancar, name="embebedor", daemon=True).start()

    def _arrancar(self):
        import subprocess
        try:
            cmd = ["nice", "-n", "10", self.servidor, "-m", self.modelo, "--embeddings", "--host", "127.0.0.1", "--port",
                   str(self.puerto), "-ngl", "0", "-t", str(self.hilos), "-c", "2048", "-b", "2048", "-ub", "2048",
                   "--no-webui"]
            self.proceso = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            limite = time.monotonic() + self.arranque_max_s
            while time.monotonic() < limite:
                if self.proceso.poll() is not None:
                    raise RuntimeError("llama-server de embeddings se cerró al arrancar")
                if self._sano():
                    self._ultimo = time.monotonic()
                    threading.Thread(target=self._vigilar, daemon=True).start()
                    return
                time.sleep(0.2)
            raise RuntimeError("llama-server de embeddings no respondió a tiempo")
        except Exception as exc:
            print(f"[MEMORIA] Embeddings no disponibles ({type(exc).__name__}); sigo con FTS5.", flush=True)
            self.detener()
            self._falla_hasta = time.monotonic() + 300          # no reintentar en bucle
        finally:
            self._arrancando = False

    def _vigilar(self):
        while self.proceso is not None and self.proceso.poll() is None:
            time.sleep(5)
            if time.monotonic() - self._ultimo > self.inactivo_s:
                self.detener()
                return

    def detener(self):
        p, self.proceso = self.proceso, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except Exception:
                p.kill()

    def vectores(self, textos, consulta=False, timeout=5.0):
        """→ matriz normalizada (n × dim) o `None` si el servidor no está listo (nunca espera al arranque)."""
        import requests
        if not self.listo():
            self.calentar()
            return None
        pre = self.pre_consulta if consulta else self.pre_doc
        try:
            r = requests.post(self._url("/v1/embeddings"), json={"input": [pre + t for t in textos]}, timeout=timeout,
                              proxies={"http": None, "https": None})
            r.raise_for_status()
            datos = sorted(r.json()["data"], key=lambda d: d["index"])
            v = np.asarray([d["embedding"] for d in datos], dtype=np.float32)
        except (requests.RequestException, KeyError, ValueError):
            return None
        self._ultimo = time.monotonic()
        norma = np.linalg.norm(v, axis=1, keepdims=True)
        return v / np.where(norma == 0, 1, norma)


class Indice:
    """Vectores de los recuerdos y búsqueda por similitud. `embebedor.vectores(textos, consulta=bool)` → matriz o None."""

    def __init__(self, ruta, embebedor, modelo_id, umbral=UMBRAL, lote=16):
        self.ruta, self.emb, self.modelo_id, self.umbral, self.lote = str(ruta), embebedor, modelo_id, float(umbral), lote
        self._cache = None                      # (firma, ids, matriz, textos)
        self._lock = threading.Lock()

    def _con(self):
        con = sqlite3.connect(self.ruta, timeout=5)
        from core import memoria_larga
        memoria_larga._conectar(self.ruta).close()      # asegura el esquema (incluida la tabla de vectores)
        return con

    def pendientes(self, con):
        return [(i, t) for i, t, h, m in con.execute(
            "SELECT h.id, h.texto, v.huella, v.modelo FROM hechos h LEFT JOIN vectores v ON v.id = h.id")
            if m != self.modelo_id or h != huella(t)]

    def sincronizar(self, maximo=64):
        """Calcula los vectores que faltan o quedaron viejos (texto cambiado o modelo distinto). → cuántos quedan o None
        si el embebedor no está listo."""
        con = self._con()
        try:
            falta = self.pendientes(con)
            for k in range(0, min(len(falta), maximo), self.lote):
                trozo = falta[k:k + self.lote]
                v = self.emb.vectores([t for _, t in trozo], timeout=30.0)
                if v is None:
                    return None
                for (i, t), fila in zip(trozo, v):
                    # solo si el texto sigue siendo el que se vectorizó: una edición reciente no se pisa con un vector viejo
                    con.execute("INSERT OR REPLACE INTO vectores(id, modelo, huella, dim, vec) "
                                "SELECT ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM hechos WHERE id = ? AND texto = ?)",
                                (i, self.modelo_id, huella(t), len(fila), fila.astype(np.float32).tobytes(), i, t))
                con.commit()
            con.execute("DELETE FROM vectores WHERE id NOT IN (SELECT id FROM hechos)")
            con.commit()
            return max(0, len(falta) - maximo)
        finally:
            con.close()

    def _matriz(self, con, sesion, ahora):
        filas = con.execute("SELECT h.id, h.texto, v.vec, v.dim, v.huella FROM hechos h JOIN vectores v ON v.id = h.id "
                            "WHERE v.modelo = ? AND v.huella IS NOT NULL AND (h.caduca IS NULL OR h.caduca > ?) AND h.reemplazado_por IS NULL "
                            "AND (h.alcance = 'global' OR h.sesion = ?) AND h.tipo != 'operativa'",
                            (self.modelo_id, ahora, sesion)).fetchall()
        if not filas:
            return [], None, []
        # un vector solo vale si se calculó sobre ESTE texto: si el recuerdo se editó, su significado viejo no se usa
        filas = [f for f in filas if f[4] == huella(f[1])]
        if not filas:
            return [], None, []
        dim = filas[0][3]
        filas = [f for f in filas if f[3] == dim]
        return [f[0] for f in filas], np.vstack([np.frombuffer(f[2], dtype=np.float32) for f in filas]), [f[1] for f in filas]

    def buscar(self, texto, n=3, *, sesion=None, ahora=None):
        """Los `n` recuerdos más parecidos en significado (y por encima del umbral), o `None` si no se puede hacer
        (el que llama usa FTS5). Un recuerdo sin vector todavía simplemente no participa: se indexa en la siguiente
        `sincronizar`, así que un recuerdo recién guardado se encuentra por FTS5 mientras tanto (ver `buscar_con_respaldo`)."""
        if not texto or n <= 0:
            return []
        ahora = ahora if ahora is not None else time.time()
        q = self.emb.vectores([texto], consulta=True)
        if q is None:
            return None
        con = self._con()
        try:
            ids, m, textos = self._matriz(con, sesion, ahora)
        finally:
            con.close()
        if m is None or m.shape[1] != q.shape[1]:
            return None
        sims = m @ q[0]
        orden = [i for i in np.argsort(-sims)[:n] if sims[i] >= self.umbral]
        return [textos[i] for i in orden]

    def parecidos(self, texto, n=3, umbral=0.55, *, sesion=None, ahora=None):
        """J05.b: recuerdos vigentes MUY parecidos a `texto` → [(id, texto, similitud)] (candidatos a contradicción o
        duplicado; nunca se resuelven solos). `None` si el índice no está listo."""
        q = self.emb.vectores([texto], consulta=True)
        if q is None:
            return None
        con = self._con()
        try:
            ids, m, textos = self._matriz(con, sesion, ahora if ahora is not None else time.time())
        finally:
            con.close()
        if m is None or m.shape[1] != q.shape[1]:
            return []
        sims = m @ q[0]
        return [(ids[i], textos[i], float(sims[i])) for i in np.argsort(-sims)[:n] if sims[i] >= umbral and textos[i] != texto]

    def notificar(self):
        """Hay recuerdos nuevos (o el arranque): indexa en segundo plano, sin frenar a nadie. Varias llamadas seguidas
        se juntan en una."""
        with self._lock:
            if getattr(self, "_trabajando", False):
                self._repetir = True
                return
            self._trabajando = True
        threading.Thread(target=self._mantener, name="indice-semantico", daemon=True).start()

    def _mantener(self):
        try:
            while True:
                self._repetir = False
                try:
                    restantes = self.sincronizar()
                except Exception as exc:
                    print(f"[MEMORIA] No pude indexar ({type(exc).__name__}).", flush=True)
                    break
                if restantes is None:                       # el embebedor arranca; se vuelve a intentar
                    for _ in range(100):
                        time.sleep(0.3)
                        if self.emb.listo():
                            break
                    else:
                        break
                    continue
                if not (restantes or self._repetir):
                    break
        finally:
            self._trabajando = False


def crear(config):
    """El índice según la configuración, o None (sin modelo en disco, apagado: solo FTS5)."""
    from pathlib import Path
    if not (config.get("memoria_larga") and config.get("memoria_semantica")):
        return None
    modelo = config.get("memoria_semantica_modelo")
    if not modelo or not Path(modelo).exists():
        print("[MEMORIA] Sin modelo de embeddings: solo FTS5.", flush=True)
        return None
    emb = EmbebedorLlama(modelo, config["llamacpp_server"], int(config["llamacpp_puerto"]) + 7,
                         inactivo_s=float(config.get("memoria_semantica_inactivo_s", 300)))
    return Indice(config.get("memoria_archivo", "memoria_larga.db"), emb, huella_modelo(modelo),
                  umbral=float(config.get("memoria_semantica_umbral", UMBRAL)))
