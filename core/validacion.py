"""F07: el límite de ejecución. Nada que el modelo (o un plan) proponga llega a un handler sin pasar por aquí.

Comprueba, en este orden y SIN ejecutar nada: (1) que la herramienta exista en el catálogo de este turno
—un nombre inventado se rechaza—, (2) que los argumentos cumplan su esquema (claves, requeridos, tipos,
enumeraciones) y (3) que, si la acción exige autorización explícita, exista una concesión vigente
(los permisos caducan y los de un solo uso se consumen al ejecutar).
"""
import re
import time
from dataclasses import dataclass, field

MAX_TEXTO = 1000          # R08: alcance de cualquier argumento de texto (un prompt inyectado no cabe de contrabando)

# Acciones que no se ejecutan sin una concesión explícita del usuario (confirmación en pantalla o voz).
REQUIEREN_PERMISO = frozenset({"system_shutdown", "system_reboot", "system_suspend", "reiniciar_jellyfin",
                               "borrar_historial", "olvidar", "quitar_recordatorios", "completar_recordatorio"})


@dataclass
class Validacion:
    ok: bool
    motivo: str = ""                   # herramienta_inexistente | argumentos | sin_permiso | permiso_vencido
    detalle: str = ""
    nombre: str = ""                   # nombre canónico
    args: dict = field(default_factory=dict)


class Autorizaciones:
    """Concesiones del usuario con caducidad. `conceder` las crea; `consumir` las gasta al ejecutar."""
    def __init__(self, reloj=time.monotonic):
        self._reloj = reloj
        self._c = {}                          # nombre → (vence, usos restantes)

    def conceder(self, nombre, ttl_s=30.0, usos=1):
        self._c[nombre] = (self._reloj() + ttl_s, usos)

    def estado(self, nombre):
        """vigente | vencida | ninguna"""
        if nombre not in self._c:
            return "ninguna"
        vence, usos = self._c[nombre]
        return "vigente" if usos > 0 and self._reloj() <= vence else "vencida"

    def consumir(self, nombre):
        if self.estado(nombre) != "vigente":
            return False
        vence, usos = self._c[nombre]
        self._c[nombre] = (vence, usos - 1)
        return True

    def revocar(self, nombre=None):
        self._c.pop(nombre, None) if nombre else self._c.clear()


def _tipo_ok(tipo, valor):
    if tipo == "string":
        return isinstance(valor, str)
    if tipo == "integer":
        return isinstance(valor, int) and not isinstance(valor, bool)
    if tipo == "number":
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    if tipo == "boolean":
        return isinstance(valor, bool)
    if tipo == "array":
        return isinstance(valor, list)
    if tipo == "object":
        return isinstance(valor, dict)
    return True


def coaccionar(esquema, args):
    """R08: los atajos (regex) entregan números como texto («20»); se convierten SOLO si el esquema pide un número
    y el texto es exactamente un número. Cualquier otra cosa se deja como vino y la rechaza `validar_argumentos`."""
    props = esquema.get("parameters", {}).get("properties", {})
    salida = dict(args)
    for k, v in args.items():
        tipo = (props.get(k) or {}).get("type")
        if isinstance(v, str):
            t = v.strip()
            if tipo == "integer" and re.fullmatch(r"[+-]?\d+", t):
                salida[k] = int(t)
            elif tipo == "number" and re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", t):
                salida[k] = float(t.replace(",", "."))
        elif tipo == "integer" and isinstance(v, float) and v.is_integer():
            salida[k] = int(v)
    return salida


def validar_argumentos(esquema, args):
    """→ '' si están bien, o el motivo."""
    params = esquema.get("parameters", {})
    props = params.get("properties", {})
    for k in args:
        if k not in props:
            return f"argumento no admitido: {k}"
    for k in params.get("required", []):
        if k not in args:
            return f"falta el argumento requerido: {k}"
    for k, v in args.items():
        t = props[k].get("type")
        if not _tipo_ok(t, v):
            return f"{k} debe ser {t}"
        if "enum" in props[k] and v not in props[k]["enum"]:
            return f"{k} debe ser uno de {props[k]['enum']}"
        # alcance: acotado por el esquema o, en los textos, por MAX_TEXTO y sin caracteres nulos
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in props[k] and v < props[k]["minimum"]:
                return f"{k} debe ser al menos {props[k]['minimum']}"
            if "maximum" in props[k] and v > props[k]["maximum"]:
                return f"{k} debe ser como mucho {props[k]['maximum']}"
        if isinstance(v, str) and (len(v) > props[k].get("maxLength", MAX_TEXTO) or "\x00" in v):
            return f"{k} es demasiado largo o no es texto"
    return ""


def validar_llamada(nombre, args, esquemas, nombre_canonico=lambda n: (n or "").lower().strip(),
                    autorizaciones=None, requieren=REQUIEREN_PERMISO):
    """Valida una llamada propuesta contra el catálogo `esquemas` (lista de {function: {...}})."""
    canon = nombre_canonico(nombre)
    catalogo = {s["function"]["name"]: s["function"] for s in esquemas}
    if canon not in catalogo:
        return Validacion(False, "herramienta_inexistente", f"No existe la herramienta «{nombre}».", canon)
    if not isinstance(args, dict):
        return Validacion(False, "argumentos", "Los argumentos deben ser un objeto.", canon)
    args = coaccionar(catalogo[canon], args)
    error = validar_argumentos(catalogo[canon], args)
    if error:
        return Validacion(False, "argumentos", error, canon, args)
    if canon in requieren:
        est = autorizaciones.estado(canon) if autorizaciones else "ninguna"
        if est != "vigente":
            return Validacion(False, "permiso_vencido" if est == "vencida" else "sin_permiso",
                              "La autorización venció." if est == "vencida" else "Falta la autorización del usuario.",
                              canon, args)
    return Validacion(True, "", "", canon, args)


def ejecutar_validado(nombre, args, esquemas, ejecutar, nombre_canonico=lambda n: (n or "").lower().strip(),
                      autorizaciones=None):
    """Valida y, solo si todo está bien, llama a `ejecutar(nombre_canónico, args)`. → (Validacion, resultado)."""
    v = validar_llamada(nombre, args, esquemas, nombre_canonico, autorizaciones)
    if not v.ok:
        return v, None
    if v.nombre in REQUIEREN_PERMISO and not (autorizaciones and autorizaciones.consumir(v.nombre)):
        return Validacion(False, "permiso_vencido", "La autorización venció.", v.nombre, v.args), None
    return v, ejecutar(v.nombre, v.args)
