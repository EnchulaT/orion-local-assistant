"""D23: la agenda tal como la muestra y edita el tablero, sobre el MISMO almacén que usa la voz.

Cada fila lleva `estado` (pendiente · vencido · avisado · hecho), cuándo vence en palabras, el estado de entrega
por canal (visual / voz, tal como lo deja el Vigilante de D12) y una `version`: huella del contenido de la fila.
`editar` exige esa versión: si mientras tanto cambió por voz o desde otra pestaña, se rechaza (`VersionVieja`) en
vez de pisar. Editar la fecha rehabilita el aviso (como «aplaza» y «cambia la hora»); marcar hecho no avisa.
"""
import datetime as dt
import hashlib
import json

from core.recordatorios import cuando_de, describir_cuando, describir_retraso

CAMPOS_EDITABLES = ("texto", "cuando", "hecho")


class VersionVieja(ValueError):
    pass


def _fila(r):
    return {k: r.get(k) for k in ("id", "texto", "cuando", "app", "repite", "avisado", "hecho", "al_volver", "al_hablar", "entregas")}


def version(r):
    return hashlib.sha1(json.dumps(_fila(r), sort_keys=True, default=str).encode()).hexdigest()[:10]


def estado_de(r, ahora):
    if r.get("hecho"):
        return "hecho"
    if r.get("avisado"):
        return "avisado"
    c = cuando_de(r) if r.get("cuando") else None
    return "vencido" if c and c <= ahora else "pendiente"


def _vence(r, ahora):
    c = cuando_de(r) if r.get("cuando") else None
    if not c:
        return "sin fecha"
    return describir_retraso(c, ahora) if c <= ahora else describir_cuando(c, ahora)


def _canales(r):
    e = r.get("entregas") or {}
    return {c: (e.get(c) or {}).get("estado") for c in ("visual", "voz")}


def listar(almacen, ahora=None, hechos=15):
    """Activos primero (vencidos arriba, luego por fecha) y los últimos `hechos` completados."""
    ahora = ahora or dt.datetime.now()
    def orden(r):
        c = cuando_de(r) if r.get("cuando") else None
        return (c is None, c or ahora)
    activos = sorted(almacen.activos(), key=orden)
    hist = list(almacen.historicos())[-hechos:]
    return [{"id": r["id"], "texto": r["texto"], "cuando": r.get("cuando"), "app": r.get("app"), "repite": r.get("repite"),
             "estado": estado_de(r, ahora), "vence": _vence(r, ahora), "entregas": _canales(r), "version": version(r)}
            for r in [*activos, *hist]]


def editar(almacen, ident, version_base, cambios, ahora=None):
    """Aplica `cambios` ({texto, cuando ISO, hecho}) si la fila sigue en `version_base`. → la fila nueva."""
    ahora = ahora or dt.datetime.now()
    extra = set(cambios) - set(CAMPOS_EDITABLES)
    if extra:
        raise ValueError(f"campo no editable: {sorted(extra)[0]}")
    actual = next((r for r in [*almacen.activos(), *almacen.historicos()] if r["id"] == ident), None)
    if actual is None:
        raise KeyError(ident)
    if version(actual) != version_base:
        raise VersionVieja("cambió mientras lo editabas; recarga la agenda")
    campos = {}
    if "texto" in cambios:
        texto = " ".join(str(cambios["texto"]).split())
        if not texto or len(texto) > 300:
            raise ValueError("el texto debe tener entre 1 y 300 caracteres")
        campos["texto"] = texto
    if "cuando" in cambios:
        try:
            nuevo = dt.datetime.fromisoformat(str(cambios["cuando"]))
        except ValueError as exc:
            raise ValueError("fecha inválida") from exc
        campos.update(cuando=nuevo.isoformat(timespec="minutes"), avisado=False, entregas={})
    if "hecho" in cambios:
        campos["hecho"] = bool(cambios["hecho"])
    if not campos:
        raise ValueError("nada que cambiar")
    almacen.marcar(ident, motivo="editado en el tablero", **campos)
    return next(f for f in listar(almacen, ahora, hechos=1000) if f["id"] == ident)
