"""J09: credenciales (claves de API) en el llavero del sistema, nunca en configuración ni en registros.

Usa `secret-tool` (libsecret: gnome-keyring, KeePassXC…). La clave viaja por la ENTRADA estándar al guardar y
vuelve por la salida estándar al leer: jamás en los argumentos del proceso (visibles en `ps`). Los errores nunca
incluyen el valor. `ocultar` tapa cualquier clave conocida en un texto antes de registrarlo, y
`sin_claves_en_config` comprueba que `config.json`/`config.local.json` no guarden credenciales.
"""
import re
import subprocess

APLICACION = "orion"


class LlaveroError(RuntimeError):
    pass


class LlaveroCerrado(LlaveroError):
    """El llavero está bloqueado o no hay servicio de secretos en esta sesión."""


class ClaveAusente(LlaveroError):
    pass


def _ejecutar(cmd, entrada=None):
    try:
        return subprocess.run(cmd, input=entrada, capture_output=True, text=True, timeout=10)
    except FileNotFoundError as exc:
        raise LlaveroCerrado("secret-tool no está instalado") from exc
    except subprocess.TimeoutExpired as exc:
        raise LlaveroCerrado("el llavero no respondió (¿bloqueado?)") from exc


def _atributos(servicio):
    return ["application", APLICACION, "service", servicio]


def _fallo(proceso, que):
    """Traduce una salida de error sin copiar texto que pudiera traer el valor."""
    err = (proceso.stderr or "").lower()
    if any(p in err for p in ("locked", "dbus", "d-bus", "org.freedesktop.secrets", "cannot autolaunch", "no such interface")):
        return LlaveroCerrado(f"el llavero está cerrado o no disponible al {que}")
    return LlaveroError(f"no se pudo {que} (código {proceso.returncode})")


def guardar(servicio, valor, ejecutar=None):
    ejecutar = ejecutar or _ejecutar      # se resuelve al llamar: las pruebas pueden reemplazarlo
    if not servicio or not valor:
        raise ValueError("servicio y valor son obligatorios")
    p = ejecutar(["secret-tool", "store", "--label", f"Orión · {servicio}", *_atributos(servicio)], valor)
    if p.returncode != 0:
        raise _fallo(p, "guardar la clave")


def obtener(servicio, ejecutar=None):
    ejecutar = ejecutar or _ejecutar      # se resuelve al llamar: las pruebas pueden reemplazarlo
    p = ejecutar(["secret-tool", "lookup", *_atributos(servicio)])
    if p.returncode != 0:
        if not (p.stderr or "").strip():                 # secret-tool sale con 1 y sin mensaje si no existe
            raise ClaveAusente(f"no hay clave guardada para {servicio}")
        raise _fallo(p, "leer la clave")
    valor = p.stdout.rstrip("\n")
    if not valor:
        raise ClaveAusente(f"no hay clave guardada para {servicio}")
    return valor


def borrar(servicio, ejecutar=None):
    ejecutar = ejecutar or _ejecutar      # se resuelve al llamar: las pruebas pueden reemplazarlo
    p = ejecutar(["secret-tool", "clear", *_atributos(servicio)])
    if p.returncode != 0 and (p.stderr or "").strip():
        raise _fallo(p, "borrar la clave")


def ocultar(texto, secretos):
    """Reemplaza por «***» cada secreto conocido y los patrones típicos de claves."""
    t = str(texto)
    for s in secretos:
        if s and len(s) >= 6:
            t = t.replace(s, "***")
    return re.sub(r"\b(?:sk|pk|ghp|xox[abp])-?[A-Za-z0-9_-]{16,}\b", "***", t)


_NOMBRE_SECRETO = re.compile(r"(?i)(?:api[_-]?key|secret|token|password|passwd|contrase|clave|credencial)")
_PARECE_CLAVE = re.compile(r"^(?:sk|pk|ghp|xox[abp])-?[A-Za-z0-9_-]{16,}$|^[A-Za-z0-9+/_=-]{32,}$")


def sin_claves_en_config(config):
    """Rutas de la configuración que parecen guardar una credencial ([] si está limpia). Una referencia al llavero
    (``llavero:servicio``) es válida; un valor vacío también."""
    sospechosas = []

    def mirar(valor, ruta):
        if isinstance(valor, dict):
            for k, v in valor.items():
                mirar(v, f"{ruta}.{k}" if ruta else str(k))
        elif isinstance(valor, list):
            for i, v in enumerate(valor):
                mirar(v, f"{ruta}[{i}]")
        elif isinstance(valor, str) and valor and not valor.startswith("llavero:"):
            nombre = ruta.rsplit(".", 1)[-1]
            if (_NOMBRE_SECRETO.search(nombre) and len(valor) >= 8) or _PARECE_CLAVE.match(valor):
                sospechosas.append(ruta)
    mirar(config, "")
    return sospechosas


def resolver(valor, ejecutar=None):
    ejecutar = ejecutar or _ejecutar      # se resuelve al llamar: las pruebas pueden reemplazarlo
    """«llavero:deepseek» → la clave guardada; cualquier otro valor se devuelve igual."""
    if isinstance(valor, str) and valor.startswith("llavero:"):
        return obtener(valor.split(":", 1)[1], ejecutar)
    return valor
