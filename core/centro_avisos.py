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
import threading

ORDEN = {"critico": 0, "aviso": 1, "recuperado": 2}


class CentroAvisos:
    def __init__(self, monitores, avisar, disponible=lambda: True, maximo=3, intervalo_s=15.0):
        self.monitores, self.avisar, self.disponible = list(monitores), avisar, disponible
        self.maximo, self.intervalo_s = maximo, float(intervalo_s)
        self.activos = {}               # clave → Incidente anunciado y aún vigente
        self._pendientes = {}           # clave → Incidente por decir (voz no disponible o excede `maximo`)
        self._fin, self._hilo = threading.Event(), None
        self.rondas = 0

    def revisar(self):
        """Una ronda: muestrea cada monitor (un fallo no frena a los demás) y entrega lo que toque."""
        self.rondas += 1
        for m in self.monitores:
            try:
                nuevos = m.muestrear()
            except Exception as exc:
                print(f"[AVISOS] {getattr(m, 'origen', '?')} falló ({type(exc).__name__})", flush=True)
                continue
            for inc in nuevos:
                self._registrar(inc)
        return self.entregar()

    def _registrar(self, inc):
        if inc.nivel == "recuperado":
            self._pendientes.pop(inc.clave, None)                  # lo que no se llegó a decir, ya no importa
            if self.activos.pop(inc.clave, None) is not None:
                self._pendientes[inc.clave + "#fin"] = inc         # se había anunciado: se dice que pasó
            return
        if inc.clave in self.activos or inc.clave in self._pendientes:
            return                                                 # ya anunciado o a punto de serlo
        self._pendientes[inc.clave] = inc

    def entregar(self):
        """Dice lo pendiente si se puede hablar. → texto dicho o ''."""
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
        for clave, inc in elegidos:
            del self._pendientes[clave]
            if inc.nivel != "recuperado":
                self.activos[clave] = inc
        self.avisar(texto)
        return texto

    def estado(self):
        return {"activos": sorted(self.activos), "pendientes": sorted(self._pendientes), "rondas": self.rondas}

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


def crear(config, almacen, avisar, disponible=lambda: True):
    """El centro con los monitores que pide la configuración (`monitores_activos`; apagado por defecto: un
    monitor que habla sin que se lo pidan es una decisión del usuario). → CentroAvisos o None."""
    if not config.get("monitores_activos"):
        return None
    import datetime as dt
    from core import monitores as mo
    from core.descargas import MonitorDescargas
    lista = [mo.MonitorRAM(float(config.get("monitor_ram_pct", 90))), mo.MonitorDisco(),
             mo.MonitorCPU(float(config.get("monitor_cpu_pct", 85))), mo.MonitorRed(), mo.MonitorBateria(),
             MonitorDescargas(), mo.MonitorAgenda(almacen.activos, dt.datetime.now)]
    return CentroAvisos(lista, avisar, disponible, intervalo_s=float(config.get("monitores_intervalo_s", 15)))
