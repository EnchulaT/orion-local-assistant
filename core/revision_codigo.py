"""J21: el código generado por Orión (o por una IA) NO entra al repositorio sin revisión humana.

Flujo: `proponer` (con el código, las pruebas hechas en aislamiento J20, los riesgos y cómo revertir) →
`presentar` (texto para que el usuario lo lea) → el usuario `aprobar` o `rechazar` → `incorporar`.
`incorporar` se niega si: no hay aprobación, hubo rechazo, el código cambió DESPUÉS de aprobarlo (la aprobación
va atada a la huella del contenido), las pruebas no pasaron, o el destino queda fuera de `tools/mis_tools/`.
Al incorporar guarda una copia del archivo anterior para poder revertir.
"""
import hashlib
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

DESTINOS_PERMITIDOS = ("tools/mis_tools",)


class NoIncorporable(RuntimeError):
    pass


def huella(texto):
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


@dataclass
class Cambio:
    destino: str                       # ruta relativa a la raíz del proyecto
    codigo: str
    resumen: str
    pruebas_ok: bool                   # ¿pasó la prueba aislada de J20 SOBRE ESTE código (misma huella)?
    pruebas_detalle: str = ""
    riesgos: list = field(default_factory=list)
    reversion: str = ""
    estado: str = "pendiente"          # pendiente | aprobado | rechazado | incorporado
    aprobado_huella: str = ""
    motivo: str = ""
    copia: str = ""
    huella_probada: str = ""          # huella del código que pasó J20


def proponer(destino, codigo, resumen, informe=None, riesgos=(), reversion=""):
    """`informe`: el `Informe` de `aislamiento.probar` (o None si no se probó, lo que impide incorporar)."""
    ok = bool(informe is not None and informe.todo_ok and informe.huella == huella(codigo))
    if informe is None:
        detalle = "sin pruebas"
    elif informe.huella != huella(codigo):
        detalle = "las pruebas son de OTRO código (la huella no coincide)"
    elif not informe.aislado:
        detalle = f"sin aislamiento válido ({informe.abortado or 'no se ejecutó en el sandbox'})"
    else:
        detalle = "todas pasaron" if ok else f"fallaron o se abortaron ({informe.abortado or 'errores'})"
    return Cambio(destino, codigo, resumen, ok, detalle, list(riesgos),
                  reversion or f"restaurar la copia anterior de {destino} (o borrarlo si era nuevo)",
                  huella_probada=huella(codigo) if ok else "")


def presentar(c):
    """El texto que se le muestra al usuario para decidir."""
    return "\n".join([
        f"Cambio propuesto: {c.resumen}", f"Archivo: {c.destino}", f"Huella del código: {huella(c.codigo)}",
        f"Pruebas en aislamiento: {c.pruebas_detalle}",
        "Riesgos: " + ("; ".join(c.riesgos) if c.riesgos else "ninguno declarado"),
        f"Cómo revertirlo: {c.reversion}", "--- código ---", c.codigo])


def aprobar(c, quien="usuario"):
    if c.estado in ("rechazado", "incorporado"):
        raise NoIncorporable(f"el cambio está {c.estado}")
    c.estado, c.aprobado_huella, c.motivo = "aprobado", huella(c.codigo), f"aprobado por {quien}"
    return c


def rechazar(c, motivo=""):
    if c.estado == "incorporado":
        raise NoIncorporable("ya está incorporado; reviértelo en vez de rechazarlo")
    c.estado, c.motivo = "rechazado", motivo or "rechazado"
    return c


def incorporar(c, raiz, ahora=None):
    raiz = Path(raiz).resolve()
    if c.estado != "aprobado":
        raise NoIncorporable(f"sin aprobación del usuario (estado: {c.estado})")
    if c.aprobado_huella != huella(c.codigo):
        c.estado = "pendiente"
        raise NoIncorporable("el código cambió después de aprobarlo; hay que revisarlo otra vez")
    if not c.pruebas_ok or c.huella_probada != huella(c.codigo):
        raise NoIncorporable("las pruebas en aislamiento no pasaron")
    destino = (raiz / c.destino).resolve()
    if not any(str(destino).startswith(str((raiz / d).resolve()) + "/") for d in DESTINOS_PERMITIDOS) or destino.suffix != ".py":
        raise NoIncorporable(f"destino no permitido: {c.destino}")
    if destino.exists():
        copia = destino.with_name(f"{destino.name}.{int(time.time() if ahora is None else ahora)}.bak")
        shutil.copy2(destino, copia)
        c.copia = str(copia.relative_to(raiz))
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(c.codigo, encoding="utf-8")
    c.estado = "incorporado"
    return destino


def revertir(c, raiz):
    """Deja el archivo como estaba antes de incorporar (borra el nuevo si no había uno)."""
    raiz = Path(raiz).resolve()
    destino = (raiz / c.destino).resolve()
    if c.estado != "incorporado":
        raise NoIncorporable("no está incorporado")
    if c.copia:
        shutil.copy2(raiz / c.copia, destino)
        (raiz / c.copia).unlink()
    else:
        destino.unlink(missing_ok=True)
    c.estado = "aprobado"
