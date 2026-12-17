"""Interruptor global de internet (`"internet": false`): ninguna salida a la red pública sin pasar por aquí.

El agente vincula SU diccionario de configuración (`vincular`), así que un cambio en caliente se respeta. La red
doméstica (TV Samsung, Jellyfin, Home Assistant: IP privada) NO pasa por este interruptor: es local y autorizada
aparte (`core/servicios_http.es_privada`, `tools/mis_tools/control_tv`). Sin vincular, se asume internet permitido
(herramientas sueltas y pruebas).
"""
_config = {}

MENSAJE = "Estás en modo sin internet."


class SinInternet(OSError):
    """Se intentó salir a internet con el modo sin internet activo (subclase de OSError: los `except OSError`
    de las fuentes la tratan como una caída de red normal)."""


def vincular(config):
    global _config
    _config = config


def hay_internet():
    return bool(_config.get("internet", True))


def exigir():
    """Llámala justo antes de cualquier conexión pública. Lanza `SinInternet` sin abrir ningún socket."""
    if not hay_internet():
        raise SinInternet(MENSAJE)
