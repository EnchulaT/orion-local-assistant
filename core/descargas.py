"""G16: avisar cuando termina una descarga, sin anuncios repetidos.

Mira las carpetas de descargas buscando archivos parciales (`.part` de Firefox, `.crdownload` de Chrome,
`.aria2`, `.download`…). Una descarga seguida pasa por uno de estos finales, y cada uno se anuncia UNA vez:
- éxito: el parcial desapareció y existe el archivo final;
- cancelada: el parcial desapareció y no hay archivo final;
- estancada (error): el parcial sigue ahí pero no crece desde hace `estancada_s` (se avisa una vez; si
  luego termina, también se anuncia el final).
Solo lee nombres y tamaños; no abre ni borra archivos.
"""
import os
import re
import time
import unicodedata
from pathlib import Path

from core.monitores import Incidente

SUFIJOS = (".part", ".crdownload", ".aria2", ".download", ".opdownload")


def _listar(carpetas):
    """{ruta del parcial: tamaño}. Una carpeta ilegible se ignora."""
    filas = {}
    for c in carpetas:
        try:
            for e in os.scandir(os.path.expanduser(c)):
                if e.is_file(follow_symlinks=False) and e.name.endswith(SUFIJOS):
                    filas[e.path] = e.stat().st_size
        except OSError:
            continue
    return filas


def _legible_real(ruta):
    carpeta = os.path.dirname(ruta)
    return os.path.isdir(carpeta) and os.access(carpeta, os.R_OK | os.X_OK)


def _identificar(ruta):
    """Identidad estable de ESE archivo parcial (sobrevive a un reinicio del agente; una descarga nueva del
    mismo nombre es otra)."""
    try:
        return str(os.stat(ruta).st_ino)
    except OSError:
        return "0"


def _plano(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c))


def evento_de(descarga_id):
    return f"descarga_termino:{descarga_id}"


def _final(ruta):
    for s in SUFIJOS:
        if ruta.endswith(s):
            return ruta[: -len(s)]
    return ruta


class MonitorDescargas:
    origen = "descargas"

    def __init__(self, carpetas=("~/Descargas", "~/Downloads"), estancada_s=120.0, listar=_listar,
                 existe=os.path.exists, reloj=time.monotonic, identificar=_identificar, esperados=None, legible=None):
        self.carpetas, self.estancada_s = tuple(carpetas), estancada_s
        # R19/P1: `esperados()` → eventos «descarga_termino:<id>» de los encargos que siguen esperando. Es lo que
        # sobrevive a un reinicio: si el parcial de ese ID ya no está (terminó, se canceló o lo sustituyeron
        # mientras Orión estaba cerrado) se resuelve aunque este monitor no lo hubiera visto nunca.
        self._esperados = esperados
        # ¿se puede leer la carpeta del parcial? Con el listado real se comprueba el disco; con uno inyectado, sí.
        self._legible = legible or (_legible_real if listar is _listar else (lambda ruta: True))
        self._listar, self._existe, self._reloj, self._identificar = listar, existe, reloj, identificar
        self._vistas = {}                      # parcial → {"tam", "creció" (instante), "estancada" (avisada)}

    def _registrar(self, ruta, tam, t):
        v = self._vistas.get(ruta)
        if v is None:
            v = self._vistas[ruta] = {"tam": tam, "creció": t, "estancada": False,
                                      "id": f"{ruta}#{self._identificar(ruta)}"}
        return v

    def en_curso(self):
        """R02: las descargas que hay ahora: [{"id", "nombre"}]. Las deja registradas para que, aunque acaben
        antes de la próxima ronda, se anuncie su final."""
        try:
            ahora, t = self._listar(self.carpetas), self._reloj()
        except OSError:
            return []
        return [{"id": self._registrar(r, tam, t)["id"], "nombre": Path(_final(r)).name} for r, tam in sorted(ahora.items())]

    def resolver(self, texto):
        """¿De qué descarga habla el usuario? → ("una", d) | ("ninguna", None) | ("varias", [d, …]).
        Con una sola en curso es esa; con varias, solo si el texto nombra a exactamente una."""
        activas = self.en_curso()
        if not activas:
            return "ninguna", None
        if len(activas) == 1:
            return "una", activas[0]
        plano = _plano(texto)
        nombradas = [d for d in activas
                     if any(len(w) >= 3 and w in plano for w in re.split(r"[^a-z0-9]+", _plano(Path(d["nombre"]).stem)))]
        return ("una", nombradas[0]) if len(nombradas) == 1 else ("varias", nombradas if len(nombradas) > 1 else activas)

    def muestrear(self):
        try:
            ahora = self._listar(self.carpetas)
        except OSError:
            return []
        t, incidentes = self._reloj(), []
        for ruta, tam in ahora.items():
            previa = self._vistas.get(ruta)
            if previa is not None and not previa["id"].endswith("#" + self._identificar(ruta)):
                incidentes.append(self._concluir(ruta, self._vistas.pop(ruta)))      # otro archivo con el mismo nombre
            v = self._registrar(ruta, tam, t)
            if tam != v["tam"]:
                v.update(tam=tam, creció=t, estancada=False)
            elif not v["estancada"] and t - v["creció"] >= self.estancada_s:
                v["estancada"] = True
                nombre = Path(_final(ruta)).name
                incidentes.append(Incidente("descargas", f"descarga:{v['id']}", "aviso",
                                            f"La descarga de {nombre} lleva un rato sin avanzar.",
                                            "", {"resultado": "estancada", "archivo": nombre, "id": v["id"]}))
        for ruta in [r for r in self._vistas if r not in ahora]:
            if not self._carpeta_legible(ruta):
                continue                      # un disco desmontado o una carpeta ilegible no es una cancelación
            incidentes.append(self._concluir(ruta, self._vistas.pop(ruta)))
        incidentes += self._reconciliar()
        return incidentes

    def _carpeta_legible(self, ruta):
        return self._legible(ruta)

    def _concluir(self, ruta, v):
        """El parcial `ruta` (identidad `v["id"]`) ya no está: terminó si existe el archivo final; si no, se canceló."""
        final = _final(ruta)
        nombre = Path(final).name
        clave = f"descarga:{v['id']}"
        if self._existe(final):
            return Incidente("descargas", clave, "recuperado", f"Terminó la descarga de {nombre}.", "",
                             {"resultado": "exito", "archivo": nombre, "tam": v.get("tam", 0), "id": v["id"]})
        return Incidente("descargas", clave, "aviso", f"Se canceló la descarga de {nombre}.", "",
                         {"resultado": "cancelada", "archivo": nombre, "id": v["id"]})

    def _reconciliar(self):
        """Encargos que esperan una descarga que este monitor ya no ve (reinicio, sustitución del archivo)."""
        if self._esperados is None:
            return []
        try:
            eventos = list(self._esperados())
        except Exception:
            return []
        vivos = {v["id"] for v in self._vistas.values()}
        carpetas = {os.path.abspath(os.path.expanduser(c)) for c in self.carpetas}
        salida, vistos = [], set()
        for evento in eventos:
            ident = evento.partition(":")[2] if evento.startswith("descarga_termino:") else ""
            ruta = ident.rpartition("#")[0]
            if not ruta or ident in vivos or ident in vistos or os.path.dirname(ruta) not in carpetas:
                continue                      # sigue en curso, ya resuelto en esta ronda o fuera de lo que se vigila
            if not self._carpeta_legible(ruta):
                continue
            vistos.add(ident)
            salida.append(self._concluir(ruta, {"id": ident}))
        return salida

    def eventos(self, incidentes):
        """Para G07: [(evento, id_evento)] de las descargas que terminaron bien; el id evita repetir tras reiniciar."""
        return [("descarga_termino", i.detalle.get("id", i.clave)) for i in incidentes if i.detalle.get("resultado") == "exito"]


def publicar_en_cola(cola, incidentes):
    """R02: conecta lo que ve el monitor con los encargos que esperan. Éxito: libera SOLO el encargo de esa
    descarga (una vez; repetir tras un reinicio no hace nada). Cancelación: ese encargo se cancela. Estancada:
    sigue esperando (el centro de avisos ya lo dijo). → IDs liberados o cancelados."""
    hechos = []
    for i in incidentes:
        d = i.detalle or {}
        if "id" not in d:
            continue
        if d.get("resultado") == "exito":
            hechos += cola.notificar(evento_de(d["id"]), d["id"])
        elif d.get("resultado") == "cancelada":
            hechos += cola.cancelar_esperando(evento_de(d["id"]), "La descarga se canceló")
    return hechos
