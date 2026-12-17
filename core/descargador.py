"""R19.d: descargas grandes fiables (modelos GGUF) sobre una conexión inestable o medida. Solo biblioteca estándar.

Qué garantiza:
- Reanudación persistente: el parcial `<destino>.part` y su `<destino>.part.json` (URL, tamaño, validador del
  origen) sobreviven a cortes y reinicios; si el origen cambió (otro ETag/tamaño) se empieza de cero.
- Respuestas verificadas: una reanudación solo se acepta con HTTP 206 y `Content-Range: bytes <tengo>-…/<total>`
  exacto. Un servidor que ignora `Range` (200) o contesta otro rango NO se anexa nunca al parcial: se reinicia el
  archivo desde cero, para no mezclar bytes. 416 con el parcial completo se verifica; con otro tamaño se reinicia.
- SHA-256 y tamaño antes de dejar el archivo en su sitio (un parcial malo se descarta y se reintenta, con tope).
- Una sola instancia por destino (`flock`): una segunda no arranca ni toca el parcial.
- Reintentos con espera progresiva (con tope y variación), respetando `Retry-After`; los errores definitivos
  (403/404/410) no se reintentan.
- Conexión de uso medido: no inicia ni reanuda sobre ella salvo `permitir_medida`, y con presupuesto diario de
  datos medidos (persistente) que detiene la descarga antes de pasarse; el progreso queda guardado.
- Velocidad actual y promedio, tiempo restante, prioridades de cola, pausa y reanudación (bandera en disco o evento).
"""
import errno
import fcntl
import hashlib
import json
import os
import random
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

BLOQUE = 1 << 18
DEFINITIVOS = {400, 401, 403, 404, 410}


class DescargaError(RuntimeError):
    pass


class YaEnCurso(DescargaError):
    """Otra instancia tiene este destino."""


class Pausada(DescargaError):
    pass


class SinPermisoDeDatos(DescargaError):
    """Conexión medida sin permiso, o presupuesto de datos agotado: nada se descarga y el parcial se conserva."""


class Definitivo(DescargaError):
    pass


# ------------------------------------------------------------------ conexión medida y presupuesto

def conexion_medida(ejecutar=subprocess.run):
    """True si la salida a internet es una conexión de uso medido (NetworkManager), False si no, None si no se sabe.
    Solo cuenta `yes`: el `yes (guessed)` de un dispositivo que NO es el de la ruta por defecto no importa, y para el de
    la ruta por defecto una suposición de NetworkManager (teléfono compartido) sí se respeta."""
    try:
        ruta = ejecutar(["ip", "-o", "route", "show", "default"], capture_output=True, text=True, timeout=3).stdout
        disp = re.search(r"\bdev\s+(\S+)", ruta)
        if not disp:
            return None
        valor = ejecutar(["nmcli", "-g", "GENERAL.METERED", "dev", "show", disp.group(1)],
                         capture_output=True, text=True, timeout=3).stdout.strip().lower()
    except (OSError, subprocess.SubprocessError):
        return None
    if valor.startswith("yes"):
        return True
    if valor.startswith("no"):
        return False
    return None


class Presupuesto:
    """Bytes descargados por día sobre conexión medida, en un JSON. `limite=None` = sin tope."""

    def __init__(self, ruta, limite=None, hoy=date.today):
        self.ruta, self.limite, self._hoy = Path(ruta), limite, hoy

    def _leer(self):
        try:
            d = json.loads(self.ruta.read_text())
            if d.get("dia") == self._hoy().isoformat():
                return int(d.get("bytes", 0))
        except (OSError, ValueError, TypeError):
            pass
        return 0

    def usado(self):
        return self._leer()

    def restante(self):
        return None if self.limite is None else max(0, int(self.limite) - self._leer())

    def sumar(self, n):
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps({"dia": self._hoy().isoformat(), "bytes": self._leer() + int(n)}))
        os.replace(tmp, self.ruta)


# ------------------------------------------------------------------ medición

class Velocidad:
    """Velocidad actual (ventana deslizante) y promedio; con eso, el tiempo restante."""

    def __init__(self, reloj=time.monotonic, ventana_s=10.0):
        self._reloj, self.ventana_s = reloj, ventana_s
        self._t0, self._total, self._muestras = None, 0, []

    def sumar(self, n):
        t = self._reloj()
        if self._t0 is None:
            self._t0 = t
        self._total += n
        self._muestras.append((t, n))
        while self._muestras and t - self._muestras[0][0] > self.ventana_s:
            self._muestras.pop(0)

    def actual(self):
        if len(self._muestras) < 2:
            return 0.0
        dt = self._muestras[-1][0] - self._muestras[0][0]
        return sum(n for _, n in self._muestras[1:]) / dt if dt > 0 else 0.0

    def promedio(self):
        if self._t0 is None:
            return 0.0
        dt = self._reloj() - self._t0
        return self._total / dt if dt > 0 else 0.0

    def restante_s(self, faltan):
        v = self.actual() or self.promedio()
        return faltan / v if v > 0 else None


# ------------------------------------------------------------------ utilidades

def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def espera_progresiva(intento, base=2.0, tope=300.0, azar=random.random):
    """2, 4, 8… hasta `tope`, con hasta 25 % de variación (para no sincronizar reintentos)."""
    return min(tope, base * (2 ** max(0, intento - 1))) * (0.75 + 0.25 * azar())


def _parsear_content_range(valor):
    m = re.fullmatch(r"\s*bytes\s+(\d+)-(\d+)/(\d+|\*)\s*", valor or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), (None if m.group(3) == "*" else int(m.group(3)))


def abrir_urllib(url, cabeceras, timeout):
    """→ (estado, cabeceras (minúsculas), flujo con .read()). Los errores HTTP vuelven como estado, no como excepción."""
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=cabeceras), timeout=timeout)
        return r.status, {k.lower(): v for k, v in r.headers.items()}, r
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc


class Control:
    """Pausa/reanudación: un evento (en el mismo proceso) o una bandera en disco (`touch` desde otro proceso)."""

    def __init__(self, bandera=None):
        self.bandera = Path(bandera) if bandera else None
        self._pausa = threading.Event()

    def pausar(self):
        self._pausa.set()

    def reanudar(self):
        self._pausa.clear()

    def pausada(self):
        return self._pausa.is_set() or bool(self.bandera and self.bandera.exists())


# ------------------------------------------------------------------ una descarga

class Descarga:
    def __init__(self, url, destino, tam=None, sha=None, *, cabeceras=None, abrir=abrir_urllib, dormir=time.sleep,
                 reloj=time.monotonic, log=lambda *a: None, timeout=60.0, max_intentos=None, max_hash=3,
                 permitir_medida=False, medida=conexion_medida, presupuesto=None, control=None, azar=random.random,
                 espera_tope=300.0, progreso=None, intervalo_log_s=60.0, intervalo_medida_s=2.0, medida_desconocida_permite=True,
                 avance_minimo=1 << 16):
        self.url, self.destino = url, Path(destino)
        self.parcial = self.destino.with_name(self.destino.name + ".part")
        self.estado_ruta = self.destino.with_name(self.destino.name + ".part.json")
        self.cerrojo_ruta = self.destino.with_name(self.destino.name + ".lock")
        self.tam, self.sha = tam, (sha or "").lower() or None
        self.cabeceras = dict(cabeceras or {})
        self._abrir, self._dormir, self._reloj, self.log = abrir, dormir, reloj, log
        self.timeout, self.max_intentos, self.max_hash = timeout, max_intentos, max_hash
        self.permitir_medida, self._medida = permitir_medida, medida
        self.presupuesto, self.control, self._azar = presupuesto, control or Control(), azar
        self.espera_tope, self.progreso, self.intervalo_log_s = espera_tope, progreso, intervalo_log_s
        self.intervalo_medida_s, self.medida_desconocida_permite = intervalo_medida_s, medida_desconocida_permite
        self.avance_minimo = avance_minimo
        self._medida_cache, self._medida_t = None, None
        self.velocidad = Velocidad(reloj)
        self.intentos = 0

    # --- estado persistente
    def _guardar_estado(self, **datos):
        tmp = self.estado_ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos))
        os.replace(tmp, self.estado_ruta)

    def _leer_estado(self):
        try:
            return json.loads(self.estado_ruta.read_text())
        except (OSError, ValueError):
            return {}

    def _reiniciar(self, motivo):
        self.log("  reinicio desde cero:", self.destino.name, "-", motivo)
        for p in (self.parcial, self.estado_ruta):
            try:
                p.unlink()
            except FileNotFoundError:
                pass

    # --- política
    def _comprobar_datos(self):
        if self.control.pausada():
            raise Pausada(f"{self.destino.name} está en pausa")
        self._vigilar_red(forzar=True)
        if self.presupuesto is not None and self._medida_cache is not False and self.presupuesto.restante() == 0:
            raise SinPermisoDeDatos("se agotó el presupuesto de datos del día")

    def _vigilar_red(self, forzar=False):
        """Consulta (con caché de `intervalo_medida_s`) si la red es medida; sin permiso, corta con SinPermisoDeDatos.
        Se llama antes de pedir y entre bloques: un cambio de Wi-Fi a datos móviles a media descarga la detiene."""
        t = self._reloj()
        if forzar or self._medida_t is None or t - self._medida_t >= self.intervalo_medida_s:
            self._medida_cache, self._medida_t = self._medida(), t
        if self.permitir_medida:
            return
        if self._medida_cache is True:
            raise SinPermisoDeDatos("la conexión es de uso medido y no hay permiso para descargar sobre ella")
        if self._medida_cache is None and not self.medida_desconocida_permite:
            raise SinPermisoDeDatos("no se pudo saber si la conexión es de uso medido y no hay permiso para arriesgarse")

    def _contar(self, n):
        self.velocidad.sumar(n)
        if self.presupuesto is not None and self._medida_cache is True:
            self.presupuesto.sumar(n)

    # --- bucle principal
    def bajar(self):
        """Descarga y verifica. → Path final. Lanza YaEnCurso / Pausada / SinPermisoDeDatos / Definitivo."""
        self.destino.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cerrojo_ruta, "w") as cerrojo:
            try:
                fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EACCES):
                    raise YaEnCurso(f"{self.destino.name} ya se está descargando en otra instancia") from None
                raise
            return self._bajar()

    def _completo_y_bueno(self, ruta):
        return (ruta.exists() and (self.tam is None or ruta.stat().st_size == self.tam)
                and (not self.sha or sha256(ruta) == self.sha))

    def _bajar(self):
        if self.destino.exists() and self._completo_y_bueno(self.destino):
            self.log("ya estaba", self.destino.name)
            return self.destino
        malos = 0
        while True:
            self._comprobar_datos()
            tengo = self.parcial.stat().st_size if self.parcial.exists() else 0
            if self.tam is not None and tengo > self.tam:
                self._reiniciar("el parcial es más grande que el archivo")
                continue
            if self.tam is None or tengo < self.tam:
                antes = tengo
                try:
                    self._pedir(tengo)
                except (Pausada, SinPermisoDeDatos, Definitivo):
                    raise
                except (OSError, DescargaError, ValueError) as exc:
                    self.intentos += 1
                    if self.max_intentos and self.intentos >= self.max_intentos:
                        raise DescargaError(f"{self.destino.name}: demasiados cortes ({type(exc).__name__})") from None
                    espera = getattr(exc, "reintentar_en", None) or espera_progresiva(self.intentos, tope=self.espera_tope, azar=self._azar)
                    self.log("  corte", self.destino.name, type(exc).__name__, f"- reintento en {espera:.0f} s")
                    self._dormir(espera)
                    continue
                tengo = self.parcial.stat().st_size if self.parcial.exists() else 0
                if self.tam is None or tengo < self.tam:
                    # terminó el flujo antes de tiempo: se reanuda; sin avance suficiente cuenta como intento fallido
                    if tengo - antes >= self.avance_minimo:
                        self.intentos = 0
                    else:
                        self.intentos += 1
                        if self.max_intentos and self.intentos >= self.max_intentos:
                            raise DescargaError(f"{self.destino.name}: el servidor cierra sin avanzar ({tengo} bytes)")
                        espera = espera_progresiva(self.intentos, tope=self.espera_tope, azar=self._azar)
                        self.log("  cierre prematuro sin avance", self.destino.name, f"- reintento en {espera:.0f} s")
                        self._dormir(espera)
                    continue
                self.intentos = 0
            if self._completo_y_bueno(self.parcial):
                os.replace(self.parcial, self.destino)
                try:
                    self.estado_ruta.unlink()
                except FileNotFoundError:
                    pass
                self.log("completo y verificado", self.destino.name, self.destino.stat().st_size, "bytes")
                return self.destino
            malos += 1
            self.log("  HASH O TAMAÑO NO COINCIDEN", self.destino.name)
            self._reiniciar("verificación fallida")
            if malos >= self.max_hash:
                raise DescargaError(f"{self.destino.name}: el archivo no verifica tras {malos} descargas completas")

    def _pedir(self, tengo):
        estado = self._leer_estado()
        if tengo and estado and (estado.get("url") != self.url or (self.tam and estado.get("tam") not in (None, self.tam))):
            self._reiniciar("el origen cambió")
            tengo, estado = 0, {}
        cab = dict(self.cabeceras)
        if tengo:
            cab["Range"] = f"bytes={tengo}-"
            if estado.get("validador"):
                cab["If-Range"] = estado["validador"]
        codigo, h, flujo = self._abrir(self.url, cab, self.timeout)
        try:
            if codigo in (429, 503) or 500 <= codigo < 600:
                e = DescargaError(f"HTTP {codigo}")
                ra = h.get("retry-after", "")
                e.reintentar_en = min(float(ra), self.espera_tope) if ra.isdigit() else None
                raise e
            if codigo in DEFINITIVOS:
                raise Definitivo(f"HTTP {codigo} en {self.destino.name}")
            if codigo == 416:
                total = None
                m = re.fullmatch(r"\s*bytes\s+\*/(\d+)\s*", h.get("content-range", ""))
                if m:
                    total = int(m.group(1))
                if tengo and total == tengo and (self.tam in (None, total)):
                    self.tam = total                      # ya estaba entero: se verifica abajo
                    return
                self._reiniciar("416: el rango pedido no es válido")
                return
            if codigo == 206:
                cr = _parsear_content_range(h.get("content-range"))
                if cr is None or cr[0] != tengo or (self.tam and cr[2] not in (None, self.tam)):
                    self._reiniciar("206 con Content-Range que no coincide con lo pedido")
                    return
                total = cr[2] or self.tam
                modo = "ab"
            elif codigo == 200:
                if tengo:
                    self._reiniciar("el servidor ignoró Range (200): no se anexa a un parcial")
                    return
                total = int(h["content-length"]) if h.get("content-length", "").isdigit() else self.tam
                modo = "wb"
            else:
                raise DescargaError(f"HTTP {codigo} inesperado")
            if self.tam and total and total != self.tam:
                raise Definitivo(f"el tamaño anunciado ({total}) no es el esperado ({self.tam})")
            self.tam = self.tam or total
            self._guardar_estado(url=self.url, tam=self.tam, validador=h.get("etag") or h.get("last-modified"))
            self._volcar(flujo, modo, tengo)
            if self.tam is None and codigo == 200:
                self.tam = self.parcial.stat().st_size      # sin Content-Length: lo recibido hasta el final es todo
        finally:
            try:
                flujo.close()
            except Exception:
                pass

    def _volcar(self, flujo, modo, tengo):
        ultimo_log = self._reloj()
        hecho = tengo
        with open(self.parcial, modo) as f:
            while True:
                if self.control.pausada():
                    f.flush()
                    raise Pausada(f"{self.destino.name} pausada con {hecho} bytes")
                try:
                    self._vigilar_red()
                    resto = self.presupuesto.restante() if (self.presupuesto is not None and self._medida_cache is True) else None
                    if resto == 0:
                        raise SinPermisoDeDatos("se agotó el presupuesto de datos del día")
                except SinPermisoDeDatos:
                    f.flush()
                    raise
                bloque = flujo.read(BLOQUE if resto is None else min(BLOQUE, resto))
                if not bloque:
                    break
                if self.tam and hecho + len(bloque) > self.tam:
                    bloque = bloque[: self.tam - hecho]
                f.write(bloque)
                hecho += len(bloque)
                self._contar(len(bloque))
                if self.progreso:
                    self.progreso(self, hecho)
                if self._reloj() - ultimo_log >= self.intervalo_log_s:
                    ultimo_log = self._reloj()
                    self.log("  ", self.destino.name, self.resumen(hecho))
                if self.tam and hecho >= self.tam:
                    break

    def resumen(self, hecho=None):
        hecho = hecho if hecho is not None else (self.parcial.stat().st_size if self.parcial.exists() else 0)
        pct = f"{hecho / self.tam:.1%}" if self.tam else "?"
        v, p = self.velocidad.actual(), self.velocidad.promedio()
        r = self.velocidad.restante_s(self.tam - hecho) if self.tam else None
        resto = f", faltan ~{int(r // 60)} min {int(r % 60)} s" if r is not None else ""
        return f"{pct} ({v / 1e6:.2f} MB/s ahora, {p / 1e6:.2f} MB/s promedio{resto})"


# ------------------------------------------------------------------ cola con prioridades

class Cola:
    """Descarga uno por uno: primero la mayor prioridad, y a igual prioridad el más pequeño. Un elemento pausado,
    sin permiso de datos o ya en curso en otra instancia se salta y se anota, sin frenar a los demás."""

    def __init__(self, elementos, log=lambda *a: None):
        self.elementos, self.log = list(elementos), log
        self.resultados = {}

    def ordenados(self):
        return sorted(self.elementos, key=lambda e: (-e.get("prioridad", 0), e.get("tam") or 1 << 62))

    def correr(self, fabricar):
        """`fabricar(elemento) -> Descarga`."""
        for e in self.ordenados():
            nombre = e["destino"]
            try:
                fabricar(e).bajar()
                self.resultados[nombre] = "completo"
            except YaEnCurso:
                self.resultados[nombre] = "en curso en otra instancia"
            except Pausada:
                self.resultados[nombre] = "pausada"
            except SinPermisoDeDatos as exc:
                self.resultados[nombre] = f"sin datos: {exc}"
            except DescargaError as exc:
                self.resultados[nombre] = f"falló: {exc}"
            self.log("cola:", nombre, "→", self.resultados[nombre])
        return self.resultados
