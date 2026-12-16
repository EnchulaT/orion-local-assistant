"""Acciones del servidor con destino local fijo y confirmación independiente para el reinicio."""
from core import servidor_casa as casa
from tools.charla import _orden
from tools.decorator import tool

_J = r"(?:jelly\s*fin|yeli\s*fin)"
_VER = r"(?:(?:revisa(?:r)?|mira(?:r)?|ver|averigua|comprueba|dime|consulta)\s+)?"
_ESTADO = r"(?:(?:el\s+)?estado\s+(?:de|del)\s+|(?:si\s+)?(?:el\s+)?(?:proceso\s+de\s+|servicio\s+de\s+)?)"


@tool(descripcion="Read Jellyfin's systemd status on the home server", config_flag="servidor_ssh",
      patrones=_orden(_VER + _ESTADO + _J + r"(?:\s+(?:se\s+par[oó]|funciona|est[aá]\s+"
                       r"(?:activo|detenido|ca[ií]do|encendido|corriendo|funcionando)))?",
                       _VER + r"(?:si\s+)?(?:se\s+par[oó]|funciona|c[oó]mo\s+est[aá]|est[aá]\s+(?:activo|ca[ií]do|corriendo))\s+" + _J,
                       r"no puedo entrar a " + _J + r"(?:\W+(?:puedes|podr[ií]as)\s+(?:ver|revisar) si "
                       r"(?:el proceso se par[oó]|se par[oó] el proceso))?"))
def consultar_jellyfin(context=None):
    return casa.estado_jellyfin(context.config)


@tool(descripcion="Count accessible Jellyfin error records from the last hour", config_flag="servidor_ssh",
      patrones=_orden(_VER + r"(?:los\s+)?(?:logs|errores|registros)\s+de\s+" + _J))
def consultar_errores_jellyfin(context=None):
    return casa.errores_jellyfin(context.config)


@tool(descripcion="Read Docker Compose status for the arr-stack project", config_flag="servidor_ssh",
      patrones=_orden(_VER + r"(?:(?:el\s+)?estado\s+(?:de|del)\s+)?(?:el\s+)?arr[ -]?stack"))
def consultar_arr(context=None):
    return casa.estado_arr(context.config)


@tool(descripcion="Ask to confirm a Jellyfin restart on the home server", config_flag="servidor_ssh",
      patrones=_orden(r"reinicia(?:r)?\s+(?:(?:el\s+)?servicio\s+de\s+)?" + _J))
def reiniciar_jellyfin(context=None):
    return "CONFIRM_ACTION::reiniciar_jellyfin"
