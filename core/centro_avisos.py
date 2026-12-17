"""G18: centro de avisos. Reúne lo que dicen los monitores (G10–G17), lo agrupa, lo prioriza y evita que
se repita, y lo entrega por voz solo cuando se puede hablar (H06/G08).

- Un incidente se anuncia UNA vez mientras dura (por `clave`); cuando el monitor informa que se recuperó,
  se borra (se rearma) y, si se había anunciado, se dice una línea corta de que ya pasó.
- Varios incidentes de la misma ronda se dicen juntos, el más grave primero, máximo `maximo` por aviso
  (el resto queda para la ronda siguiente, no se pierde).
- En reposo no llama al modelo: este módulo ni lo recibe. Solo lee los monitores y compara.
- Las propuestas («¿quieres que cierre X?») se dicen como pregunta; no ejecuta nada. Cerrar procesos,
  borrar o reiniciar exige petición y confirmación del usuario (niveles de autonomía de la guía).
"""
from core import fallos
import itertools
import threading
import time

ORDEN = {"critico": 0, "aviso": 1, "recuperado": 2}


class CentroAvisos:
    def __init__(self, monitores, avisar, disponible=lambda: True, maximo=3, intervalo_s=15.0, suscriptores=(), reloj=time.monotonic,
                 enviando_max_s=120.0, reintentos=3, con_recibo=False):
        self.monitores, self.avisar, self.disponible = list(monitores), avisar, disponible
        self.maximo, self.intervalo_s = maximo, float(intervalo_s)
        self.activos = {}               # clave → Incidente anunciado y aún vigente
        self._pendientes = {}           # clave → Incidente por decir (voz no disponible o excede `maximo`)
        self._fin, self._hilo = threading.Event(), None
        self.rondas = 0
        # R04: lo que ya salió a decir y espera el recibo de la voz: {token: {"inc": {clave: Incidente}, "t": instante,
        # "intento": n}}. Solo pasa a `activos` cuando suena COMPLETO; si falla o no llega el recibo vuelve a pendiente.
        self._enviando, self._tokens = {}, itertools.count(1)
        self.con_recibo = bool(con_recibo)   # True: `avisar` lleva el `Aviso` a la cola de voz, que devuelve el recibo
        self._reloj, self.enviando_max_s, self.reintentos = reloj, float(enviando_max_s), int(reintentos)
        self._intentos = {}              # clave → veces que salió a decir sin confirmarse
        self.agotados = {}               # clave → Incidente que no se pudo decir tras `reintentos` intentos
        self.suscriptores = list(suscriptores)   # R02: f(origen, incidentes) con lo que ve cada monitor

    def revisar(self):
        """Una ronda: muestrea cada monitor (un fallo no frena a los demás) y entrega lo que toque."""
        self.rondas += 1
        for m in self.monitores:
            try:
                nuevos = m.muestrear()
            except Exception as exc:
                print(f"[AVISOS] {getattr(m, 'origen', '?')} falló ({type(exc).__name__})", flush=True)
                fallos.registrar_seguro(f"monitor.{getattr(m, 'origen', '?')}", exc)
                continue
            for f in self.suscriptores:
                try:
                    f(getattr(m, "origen", ""), nuevos)
                except Exception as exc:
                    print(f"[AVISOS] suscriptor falló ({type(exc).__name__})", flush=True)
            for inc in nuevos:
                self._registrar(inc)
        return self.entregar()

    def _registrar(self, inc):
        if inc.nivel == "recuperado":
            self._pendientes.pop(inc.clave, None)                  # lo que no se llegó a decir, ya no importa
            self.agotados.pop(inc.clave, None)
            self._intentos.pop(inc.clave, None)
            for lote in self._enviando.values():                   # ni lo que está sonando: aún no era «anunciado»
                lote["inc"].pop(inc.clave, None)
            if self.activos.pop(inc.clave, None) is not None:
                self._pendientes[inc.clave + "#fin"] = inc         # se había anunciado: se dice que pasó
            return
        previo = self.activos.get(inc.clave)
        if previo is not None and ORDEN.get(inc.nivel, 9) < ORDEN.get(previo.nivel, 9):
            del self.activos[inc.clave]                            # R11: «aviso» que escala a «crítico» (batería 19 % → 9 %) se dice
        pend = self._pendientes.get(inc.clave)
        if pend is not None and ORDEN.get(inc.nivel, 9) < ORDEN.get(pend.nivel, 9):
            self._pendientes[inc.clave] = inc                      # aún sin decir: se dice el más grave
            return
        if (inc.clave in self.activos or inc.clave in self._pendientes or inc.clave in self.agotados
                or any(inc.clave in l["inc"] for l in self._enviando.values())):
            return                                                 # ya anunciado o a punto de serlo
        self._pendientes[inc.clave] = inc

    def _recibo(self, token):
        def al_sonar(ok):
            lote = self._enviando.pop(token, None)
            if lote is None:
                return                                              # recibo tardío: ese envío ya se resolvió
            for clave, inc in lote["inc"].items():
                if ok:                                              # sonó (o la usuaria lo calló: lo oyó)
                    self._intentos.pop(clave, None)
                    if inc.nivel != "recuperado":
                        self.activos[clave] = inc
                else:
                    self._devolver(clave, inc)
        return al_sonar

    def _devolver(self, clave, inc):
        """No se pudo decir: vuelve a pendiente (se reintenta en la ronda siguiente) hasta `reintentos` veces."""
        n = self._intentos[clave] = self._intentos.get(clave, 0) + 1
        if n >= self.reintentos:
            self.agotados[clave] = inc                              # visible en `estado()`, ya no se repite
            self._intentos.pop(clave, None)
        else:
            self._pendientes.setdefault(clave, inc)

    def _vencer_envios(self):
        ahora = self._reloj()
        for token in [t for t, l in self._enviando.items() if ahora - l["t"] >= self.enviando_max_s]:
            for clave, inc in self._enviando.pop(token)["inc"].items():
                self._devolver(clave, inc)

    def entregar(self):
        """Dice lo pendiente si se puede hablar. → texto dicho o ''. Pasa a `activos` solo con el recibo de la voz."""
        self._vencer_envios()
        if not self._pendientes or not self.disponible():
            return ""
        orden = sorted(self._pendientes.items(), key=lambda kv: (ORDEN.get(kv[1].nivel, 9), kv[0]))
        elegidos = orden[: self.maximo]
        por_origen = {}
        for clave, inc in elegidos:
            por_origen.setdefault(inc.origen, []).append(inc)
        partes = []
        for origen, lista in por_origen.items():                    # misma fuente → un solo párrafo
            partes.append(" ".join(i.mensaje for i in lista) + (" " + lista[0].propuesta if lista[0].propuesta else ""))
        texto = (f"Ojo, {len(partes)} cosas. " if len(partes) > 1 else "") + " ".join(partes)
        if not self.con_recibo:                                     # `avisar` sin recibo (pruebas, consola): se da por dicho
            for clave, inc in elegidos:
                del self._pendientes[clave]
                if inc.nivel != "recuperado":
                    self.activos[clave] = inc
            self.avisar(texto)
            return texto
        token = next(self._tokens)
        self._enviando[token] = {"inc": dict(elegidos), "t": self._reloj()}
        for clave, inc in elegidos:
            del self._pendientes[clave]
        from core.avisos_entrega import Aviso
        recibo = self._recibo(token)
        try:
            self.avisar(Aviso(texto, recibo))
        except Exception as exc:
            print(f"[AVISOS] No se pudo decir ({type(exc).__name__})", flush=True)
            recibo(False)
        return texto

    def estado(self):
        e = {"activos": sorted(self.activos), "pendientes": sorted(self._pendientes), "rondas": self.rondas}
        if self.con_recibo:
            e.update(enviando=sorted(c for l in self._enviando.values() for c in l["inc"]), agotados=sorted(self.agotados))
        return e

    def iniciar(self):
        def bucle():
            while not self._fin.wait(self.intervalo_s):
                try:
                    self.revisar()
                except Exception as exc:
                    print(f"[AVISOS] {type(exc).__name__}", flush=True)
        self._hilo = threading.Thread(target=bucle, name="centro-avisos", daemon=True)
        self._hilo.start()
        return self

    def parar(self):
        self._fin.set()
        if self._hilo:
            self._hilo.join(timeout=2)


def crear(config, almacen, avisar, disponible=lambda: True, trabajos=None):
    """El centro con los monitores que pide la configuración (`monitores_activos`; apagado por defecto: un
    monitor que habla sin que se lo pidan es una decisión del usuario). → CentroAvisos o None."""
    if not config.get("monitores_activos"):
        return None
    import datetime as dt
    from core import monitores as mo
    from core.descargas import MonitorDescargas
    lista = [mo.MonitorRAM(float(config.get("monitor_ram_pct", 90))), mo.MonitorDisco(),
             mo.MonitorCPU(float(config.get("monitor_cpu_pct", 85))), mo.MonitorRed(), mo.MonitorBateria(),
             MonitorDescargas(esperados=getattr(trabajos, "eventos_esperando", None)),
             mo.MonitorAgenda(almacen.activos, dt.datetime.now)]
    suscriptores = []
    if trabajos is not None:
        from core.descargas import publicar_en_cola
        suscriptores.append(lambda origen, inc: publicar_en_cola(trabajos, inc) if origen == "descargas" else None)
    return CentroAvisos(lista, avisar, disponible, intervalo_s=float(config.get("monitores_intervalo_s", 15)),
                        suscriptores=suscriptores, con_recibo=True)
