"""Monitores ligeros de Orión (G10–G13…): leen un dato local cada pocos segundos, sin llamar al modelo.

Cada monitor es una clase con `muestrear() -> [Incidente]` y estado propio. Reglas comunes:
- un pico aislado no cuenta: hace falta que la condición dure `sostener` muestras seguidas;
- un incidente se avisa UNA vez y se rearma solo tras `recuperar` muestras buenas (avisa «recuperado»);
- solo PROPONEN (cerrar un proceso, liberar espacio): nunca cierran ni borran nada. Actuar exige
  petición y autorización del usuario (niveles de autonomía de la guía, sección G).
Todos reciben su lectura como función inyectable para probar sin tocar el sistema.
"""
import subprocess
from dataclasses import dataclass, field

# Procesos que ni se proponen: cerrarlos tumba la sesión o el sonido.
PROTEGIDOS = {"systemd", "hyprland", "pipewire", "wireplumber", "pipewire-pulse", "dbus-daemon", "xdg-desktop-por",
              "quickshell", "login", "sshd", "NetworkManager", "init", "kthreadd", "Xwayland"}


@dataclass
class Incidente:
    origen: str                  # «ram», «disco», «cpu», «red»…
    clave: str                   # identifica el incidente para no repetirlo («ram», «disco:/home»)
    nivel: str                   # aviso | critico | recuperado
    mensaje: str
    propuesta: str = ""          # lo que se PODRÍA hacer; vacío si no hay nada que proponer
    detalle: dict = field(default_factory=dict)


class Sostenido:
    """Histéresis por conteo: `paso(malo)` → «inicio» tras `sostener` malas seguidas, «fin» tras `recuperar`
    buenas seguidas con el incidente activo, y None el resto del tiempo."""
    def __init__(self, sostener=3, recuperar=2):
        self.sostener, self.recuperar = max(1, sostener), max(1, recuperar)
        self.activo = False
        self._malas = self._buenas = 0

    def paso(self, malo):
        if malo:
            self._malas, self._buenas = self._malas + 1, 0
            if not self.activo and self._malas >= self.sostener:
                self.activo = True
                return "inicio"
        else:
            self._buenas, self._malas = self._buenas + 1, 0
            if self.activo and self._buenas >= self.recuperar:
                self.activo = False
                return "fin"
        return None


def _gb(n):
    return f"{n / 2**30:.1f} GB"


def _leer_meminfo():
    datos = {}
    with open("/proc/meminfo") as f:
        for linea in f:
            clave, valor = linea.split(":", 1)
            datos[clave] = int(valor.split()[0]) * 1024
    return datos


def _leer_procesos(orden="rss", n=5):
    """[(nombre, pid, rss_bytes, %cpu)] de los mayores. [] si ps falla."""
    try:
        salida = subprocess.run(["ps", "-eo", "pid,comm,rss,%cpu", f"--sort=-{orden}"], capture_output=True,
                                text=True, timeout=3).stdout.splitlines()[1:]
    except (OSError, subprocess.SubprocessError):
        return []
    filas = []
    for linea in salida:
        p = linea.split(None, 3)
        if len(p) == 4:
            try:
                filas.append((p[1], int(p[0]), int(p[2]) * 1024, float(p[3].replace(",", "."))))
            except ValueError:
                continue
    return filas[:n]


class MonitorRAM:
    """G10: presión sostenida de memoria. Identifica los procesos que más pesan y solo propone intervenir."""
    origen = "ram"

    def __init__(self, umbral_pct=90.0, sostener=3, recuperar=2, leer=_leer_meminfo, procesos=_leer_procesos):
        self.umbral_pct = umbral_pct
        self._estado = Sostenido(sostener, recuperar)
        self._leer, self._procesos = leer, procesos

    def muestrear(self):
        try:
            m = self._leer()
            total, libre = m["MemTotal"], m["MemAvailable"]
        except (OSError, KeyError, ValueError):
            return []                                       # sin dato no hay incidente (ni recuperación)
        pct = 100 * (total - libre) / max(total, 1)
        swap = m.get("SwapTotal", 0) - m.get("SwapFree", 0)
        paso = self._estado.paso(pct >= self.umbral_pct)
        if paso == "inicio":
            top = [f for f in self._procesos("rss", 8) if f[0] not in PROTEGIDOS][:3]
            quienes = ", ".join(f"{n} ({_gb(r)})" for n, _p, r, _c in top)
            msg = (f"La memoria lleva un rato al {pct:.0f}% ({_gb(libre)} libres)"
                   + (f"; swap en uso {_gb(swap)}" if swap > 2**28 else "") + "."
                   + (f" Lo que más pesa: {quienes}." if quienes else ""))
            propuesta = f"¿Quieres que cierre {top[0][0]}?" if top else ""
            return [Incidente("ram", "ram", "critico" if pct >= 97 else "aviso", msg, propuesta,
                              {"pct": round(pct, 1), "procesos": [(n, p) for n, p, _r, _c in top]})]
        if paso == "fin":
            return [Incidente("ram", "ram", "recuperado", f"La memoria se normalizó: {pct:.0f}% en uso.")]
        return []


def _uso_disco(ruta):
    import shutil
    u = shutil.disk_usage(ruta)
    return u.total, u.free


def _volumen_de(ruta):
    import os
    try:
        st = os.stat(ruta)
        return (st.st_dev,)
    except OSError:
        return None


class MonitorDisco:
    """G11: poco espacio libre por volumen. Avisa al cruzar el umbral, otra vez como «crítico» si baja de la
    mitad, y «recuperado» cuando sube un 10 % por encima del umbral (sin eso, oscilar en el borde avisaría
    sin parar). Nunca borra: propone revisar qué ocupa."""
    origen = "disco"

    def __init__(self, rutas=("/", "/home"), minimo_gb=10.0, minimo_pct=5.0, sostener=2, recuperar=2,
                 uso=_uso_disco, volumen=_volumen_de):
        self.rutas, self.minimo_gb, self.minimo_pct = tuple(rutas), minimo_gb, minimo_pct
        self._sostener, self._recuperar = sostener, recuperar
        self._uso, self._volumen = uso, volumen
        self._estados = {}                        # volumen → Sostenido
        self._critico = set()

    def _bajo(self, total, libre, margen=1.0):
        return libre < self.minimo_gb * margen * 2**30 or 100 * libre / max(total, 1) < self.minimo_pct * margen

    def muestrear(self):
        incidentes, vistos = [], set()
        for ruta in self.rutas:
            vol = self._volumen(ruta)
            if vol is None or vol in vistos:      # ruta inexistente, o el mismo disco que una anterior
                continue
            vistos.add(vol)
            try:
                total, libre = self._uso(ruta)
            except OSError:
                continue
            est = self._estados.setdefault(vol, Sostenido(self._sostener, self._recuperar))
            # histéresis de recuperación: mientras haya incidente, «bueno» exige un 10 % de margen
            malo = self._bajo(total, libre, 1.1 if est.activo else 1.0)
            paso = est.paso(malo)
            clave = f"disco:{ruta}"
            if paso == "inicio":
                incidentes.append(Incidente(
                    "disco", clave, "aviso", f"Queda poco espacio en {ruta}: {_gb(libre)} libres de {_gb(total)}.",
                    f"¿Quieres que busque qué archivos grandes hay en {ruta}? No borraré nada sin que lo confirmes.",
                    {"ruta": ruta, "libre": libre, "total": total}))
            elif paso == "fin":
                self._critico.discard(vol)
                incidentes.append(Incidente("disco", clave, "recuperado",
                                            f"{ruta} volvió a tener espacio: {_gb(libre)} libres."))
            elif est.activo and vol not in self._critico and libre < self.minimo_gb * 2**29:
                self._critico.add(vol)
                incidentes.append(Incidente("disco", clave, "critico",
                                            f"El espacio en {ruta} es crítico: {_gb(libre)} libres.",
                                            "", {"ruta": ruta, "libre": libre, "total": total}))
        return incidentes


def _leer_cpu():
    """{pid: (nombre, ticks de CPU acumulados)} de /proc. Un proceso que desaparece a mitad de lectura
    simplemente no figura."""
    import os
    filas = {}
    for entrada in os.listdir("/proc"):
        if not entrada.isdigit():
            continue
        try:
            with open(f"/proc/{entrada}/stat") as f:
                texto = f.read()
        except OSError:
            continue                                # se fue mientras leíamos
        ini, fin = texto.find("("), texto.rfind(")")
        if ini < 0 or fin < ini:
            continue
        campos = texto[fin + 2:].split()
        try:
            filas[int(entrada)] = (texto[ini + 1:fin], int(campos[11]) + int(campos[12]))
        except (IndexError, ValueError):
            continue
    return filas


class MonitorCPU:
    """G12: procesos con consumo de CPU anómalo SOSTENIDO. Calcula el porcentaje entre dos muestras
    (no el promedio de toda la vida del proceso, que es lo que da `ps`), exige que dure `sostener`
    muestras y solo avisa y propone: no cierra nada. Un proceso que desaparece se da por recuperado."""
    origen = "cpu"

    def __init__(self, umbral_pct=85.0, sostener=4, recuperar=2, ignorar=(), leer=_leer_cpu,
                 reloj=None, hz=100):
        import time
        self.umbral_pct, self.ignorar = umbral_pct, set(ignorar) | PROTEGIDOS
        self._sostener, self._recuperar = sostener, recuperar
        self._leer, self._reloj, self._hz = leer, reloj or time.monotonic, hz
        self._previo = None                            # (instante, {pid: (nombre, ticks)})
        self._estados = {}                             # pid → (nombre, Sostenido)

    def muestrear(self):
        try:
            ahora = self._leer()
        except OSError:
            return []
        t = self._reloj()
        previo, self._previo = self._previo, (t, ahora)
        if previo is None or t <= previo[0]:
            return []
        dt, anterior = t - previo[0], previo[1]
        incidentes = []
        for pid, (nombre, ticks) in ahora.items():
            if nombre in self.ignorar or pid not in anterior or anterior[pid][0] != nombre:
                continue                               # nuevo (o pid reutilizado): sin base para comparar
            pct = 100 * max(0, ticks - anterior[pid][1]) / self._hz / dt
            nom, est = self._estados.setdefault(pid, (nombre, Sostenido(self._sostener, self._recuperar)))
            paso = est.paso(pct >= self.umbral_pct)
            if paso == "inicio":
                incidentes.append(Incidente(
                    "cpu", f"cpu:{pid}", "aviso",
                    f"{nombre} (pid {pid}) lleva un rato usando {pct:.0f}% de un núcleo.",
                    f"¿Quieres que cierre {nombre}?", {"pid": pid, "nombre": nombre, "pct": round(pct)}))
            elif paso == "fin":
                incidentes.append(Incidente("cpu", f"cpu:{pid}", "recuperado",
                                            f"{nombre} (pid {pid}) volvió a un consumo normal."))
        for pid in [p for p in self._estados if p not in ahora]:     # desapareció
            nombre, est = self._estados.pop(pid)
            if est.activo:
                incidentes.append(Incidente("cpu", f"cpu:{pid}", "recuperado", f"{nombre} (pid {pid}) terminó."))
        return incidentes


def _leer_red():
    """{"conectada": bool, "interfaz": str|None}: hay una interfaz física «up» con ruta por defecto.
    Solo lee /sys y /proc: no envía ningún paquete (ni ping ni DNS)."""
    import os
    con_ruta = set()
    try:
        with open("/proc/net/route") as f:
            for linea in list(f)[1:]:
                c = linea.split()
                if len(c) > 7 and c[1] == "00000000" and int(c[3], 16) & 1:     # destino 0.0.0.0 y flag UP
                    con_ruta.add(c[0])
    except OSError:
        pass
    for iface in sorted(con_ruta):
        try:
            with open(f"/sys/class/net/{iface}/operstate") as f:
                if f.read().strip() in ("up", "unknown"):                       # «unknown»: túneles y VPN
                    return {"conectada": True, "interfaz": iface}
        except OSError:
            continue
    return {"conectada": False, "interfaz": None}


class MonitorRed:
    """G13: pérdida PERSISTENTE de conexión. Una caída corta (cambio de punto de acceso, renovar DHCP) no
    avisa; si dura `sostener` muestras avisa una vez, y al volver dice cuánto duró el corte. Usa solo el
    estado local de la red: no genera tráfico de prueba hacia nadie."""
    origen = "red"

    def __init__(self, sostener=3, recuperar=2, leer=_leer_red, reloj=None):
        import time
        self._estado = Sostenido(sostener, recuperar)
        self._leer, self._reloj = leer, reloj or time.monotonic
        self._desde = None                          # instante de la primera muestra sin red

    def muestrear(self):
        try:
            conectada = bool(self._leer()["conectada"])
        except (OSError, KeyError, TypeError):
            return []
        t = self._reloj()
        if not conectada and self._desde is None:
            self._desde = t
        paso = self._estado.paso(not conectada)
        if conectada and not self._estado.activo and paso != "fin":
            self._desde = None                      # caída corta ya superada: se olvida
        if paso == "inicio":
            return [Incidente("red", "red", "aviso", "Perdí la conexión a internet y no vuelve.",
                              "Puedo seguir con lo que no necesita red: recordatorios, música local y el computador.",
                              {"desde": self._desde})]
        if paso == "fin":
            minutos = max(1, round((t - self._desde) / 60)) if self._desde is not None else 1
            self._desde = None
            return [Incidente("red", "red", "recuperado",
                              f"Volvió la conexión tras unos {minutos} minuto{'s' if minutos != 1 else ''}.")]
        return []


def _leer_bateria():
    """{"hay": bool, "pct": int|None, "cargando": bool}. Solo lee /sys/class/power_supply: sin batería
    (equipo de escritorio) o con lectura inválida devuelve «hay: False»."""
    import glob
    for ruta in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        try:
            with open(f"{ruta}/capacity") as f:
                pct = int(f.read().strip())
            with open(f"{ruta}/status") as f:
                estado = f.read().strip()
        except (OSError, ValueError):
            continue
        return {"hay": True, "pct": pct, "cargando": estado in ("Charging", "Full", "Not charging")}
    return {"hay": False, "pct": None, "cargando": False}


class MonitorBateria:
    """G09: avisa ANTES de que la batería se agote. Aviso al bajar de `umbral_pct` descargando y «crítico»
    al bajar de `critico_pct`, cada uno una sola vez. Se rearma al conectar el cargador o al subir
    `margen` puntos por encima del umbral (así oscilar en el borde no repite avisos). Un equipo sin batería
    o una lectura inválida no genera incidentes."""
    origen = "bateria"

    def __init__(self, umbral_pct=20, critico_pct=10, margen=5, leer=_leer_bateria):
        self.umbral_pct, self.critico_pct, self.margen = umbral_pct, critico_pct, margen
        self._leer = leer
        self._nivel = None                          # None | "aviso" | "critico": lo último que se avisó

    def muestrear(self):
        try:
            b = self._leer()
            if not b["hay"] or b["pct"] is None:
                return []
            pct, cargando = int(b["pct"]), bool(b["cargando"])
        except (OSError, KeyError, TypeError, ValueError):
            return []
        if self._nivel and (cargando or pct >= self.umbral_pct + self.margen):
            self._nivel = None
            motivo = "Conectaste el cargador" if cargando else "La batería subió"
            return [Incidente("bateria", "bateria", "recuperado", f"{motivo}: batería al {pct}%.")]
        if cargando:
            return []
        if pct < self.critico_pct and self._nivel != "critico":
            self._nivel = "critico"
            return [Incidente("bateria", "bateria", "critico", f"La batería está al {pct}% y se va a apagar.",
                              "Conecta el cargador ahora.", {"pct": pct})]
        if pct < self.umbral_pct and self._nivel is None:
            self._nivel = "aviso"
            return [Incidente("bateria", "bateria", "aviso", f"Queda poca batería: {pct}%.",
                              "Conviene conectar el cargador.", {"pct": pct})]
        return []


class MonitorAgenda:
    """G17: recordatorios y tareas PRÓXIMOS y VENCIDOS, para el centro de avisos (G18).
    No compite con el vigilante de recordatorios, que es quien los dice a su hora: aquí solo salen
    (1) un aviso con antelación (`adelanto_min`) y (2) los vencidos que el vigilante no logró entregar
    tras `atraso_min` (estabas fuera, se colgó el audio). Lo ya avisado, hecho o «enviando» no se repite
    y cada ocurrencia (id + fecha) se informa una sola vez."""
    origen = "agenda"

    def __init__(self, activos, ahora, adelanto_min=15, atraso_min=30):
        self._activos, self._ahora = activos, ahora           # activos() → [Recordatorio]; ahora() → datetime
        self.adelanto_min, self.atraso_min = adelanto_min, atraso_min
        self._dichos = set()                                   # (id, cuando, tipo)

    @staticmethod
    def _voz(r):
        e = (r.get("entregas") or {}).get("voz") or {}
        return e.get("estado") if e.get("ocurrencia") == (r.get("cuando") or "") else None

    def muestrear(self):
        import datetime as dt
        ahora, incidentes = self._ahora(), []
        try:
            lista = list(self._activos())
        except Exception:
            return []
        for r in lista:
            if r.get("hecho") or r.get("avisado") or not r.get("cuando") or self._voz(r) in ("enviando", "entregado"):
                continue
            try:
                c = dt.datetime.fromisoformat(r["cuando"])
            except ValueError:
                continue
            falta = (c - ahora).total_seconds() / 60
            tipo = None
            if 0 < falta <= self.adelanto_min:
                tipo = "proxima"
            elif falta <= -self.atraso_min:
                tipo = "vencida"
            clave = (r.get("id"), r["cuando"], tipo)
            if tipo is None or clave in self._dichos:
                continue
            self._dichos.add(clave)
            texto = r.get("texto", "")
            if tipo == "proxima":
                incidentes.append(Incidente("agenda", f"agenda:{r.get('id')}", "aviso",
                                            f"En {max(1, round(falta))} minutos: {texto}.", "",
                                            {"tipo": "proxima", "id": r.get("id")}))
            else:
                incidentes.append(Incidente("agenda", f"agenda:{r.get('id')}", "aviso",
                                            f"Se te pasó: {texto} (era a las {c.strftime('%H:%M')}).",
                                            "¿Lo marco como hecho o lo paso para otro momento?",
                                            {"tipo": "vencida", "id": r.get("id")}))
        return incidentes
