"""Consultas acotadas por SSH. El texto del usuario jamás se concatena con un comando."""
import ipaddress
import re
import subprocess
from pathlib import Path

COMANDOS = {
    "estado": "systemctl --no-pager show jellyfin.service --property=LoadState,ActiveState,SubState",
    "errores": "journalctl -q -u jellyfin.service --no-pager --since '-1 hour' -p err -n 20 -o json --output-fields=PRIORITY",
    "arr": "docker ps --all --filter label=com.docker.compose.project=arr-stack --format '{{.State}}'",
    "reiniciar": "systemctl --no-ask-password restart jellyfin.service",
}
REDES = tuple(ipaddress.ip_network(r) for r in
              ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "100.64.0.0/10"))
ESTADOS_DOCKER = {"created", "restarting", "running", "removing", "paused", "exited", "dead"}


def destino(config):
    pedido = config.get("servidor_ssh", "")
    m = re.fullmatch(r"([a-z_][a-z0-9_-]{0,31})@([0-9.]+)", pedido or "")
    if not m or m[1] == "root":
        raise ValueError("El destino debe ser usuario@IPv4 privada, sin root.")
    ip = ipaddress.ip_address(m[2])
    if not any(ip in red for red in REDES):
        raise ValueError("Se requiere una dirección de la LAN o Tailscale.")
    return pedido


def argumentos(config, accion):
    if accion not in COMANDOS:
        raise ValueError("Acción de servidor no permitida")
    protocolo = config.get("servidor_protocolo", "directo")
    if protocolo not in ("directo", "restringido"):
        raise ValueError("Protocolo SSH desconocido")
    if accion == "reiniciar" and (protocolo != "restringido" or config.get("servidor_reinicio_activo") is not True):
        raise ValueError("Reinicio deshabilitado")
    args = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "UpdateHostKeys=no", "-o", "ConnectTimeout=5", "-o", "ConnectionAttempts=1",
            "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
            "-o", "PermitLocalCommand=no", "-o", "RemoteCommand=none", "-o", "ControlMaster=no",
            "-o", "ControlPath=none", "-o", "ProxyJump=none", "-o", "ProxyCommand=none"]
    identidad = config.get("servidor_identidad")
    if identidad:
        clave = Path(identidad).expanduser()
        if not clave.is_absolute() or not clave.is_file():
            raise ValueError("Falta el archivo de identidad SSH")
        args.extend(["-o", "IdentitiesOnly=yes", "-i", str(clave)])
    if protocolo == "restringido":
        args.extend(["-o", "PreferredAuthentications=publickey"])
    remoto = f"orion:v1:{accion}" if protocolo == "restringido" else COMANDOS[accion]
    return args + [destino(config), remoto]


def _consulta(config, accion):
    try:
        resultado = subprocess.run(argumentos(config, accion), stdin=subprocess.DEVNULL, capture_output=True,
                                   text=True, errors="replace", timeout=30 if accion == "reiniciar" else 9,
                                   check=False)
    except (TypeError, ValueError):
        return None, "Revisá el destino, el protocolo y el archivo de identidad en la configuración local."
    except subprocess.TimeoutExpired:
        return None, ("No pude confirmar el reinicio. Revisá el estado antes de volver a pedirlo."
                      if accion == "reiniciar" else "El servidor no respondió a tiempo.")
    except OSError:
        return None, "No pude iniciar el cliente SSH."
    if resultado.returncode == 255:
        detalle = resultado.stderr.lower()
        if "permission denied" in detalle:
            return None, "El servidor respondió, pero hace falta autenticar la conexión SSH."
        if "host key" in detalle or "identification has changed" in detalle:
            return None, "No pude verificar la identidad del servidor. Revisá la clave SSH en el portátil."
        return None, "No pude conectarme al servidor de casa."
    if resultado.returncode:
        if accion == "arr" and (resultado.returncode == 77 or "permission denied" in resultado.stderr.lower()):
            return None, "La cuenta SSH no tiene permiso para consultar el estado de los contenedores."
        return None, ("El servidor no permitió reiniciar Jellyfin." if accion == "reiniciar"
                      else "No pude consultar ese servicio con los permisos actuales.")
    return resultado.stdout.strip(), None


def estado_jellyfin(config):
    salida, error = _consulta(config, "estado")
    if error:
        return error
    campos = dict(l.split("=", 1) for l in salida.splitlines() if "=" in l)
    if campos.get("LoadState") == "not-found":
        return "El servidor no encontró el servicio de Jellyfin."
    if campos.get("ActiveState") == "active" and campos.get("SubState") == "running":
        return "El proceso de Jellyfin está corriendo según systemd."
    return {"inactive": "El servicio de Jellyfin está detenido.", "failed": "El servicio de Jellyfin falló.",
            "activating": "Jellyfin está arrancando.", "deactivating": "Jellyfin se está deteniendo."}.get(
                campos.get("ActiveState"), "No pude determinar el estado de Jellyfin.")


def errores_jellyfin(config):
    salida, error = _consulta(config, "errores")
    if error:
        return error
    # Ni el modelo ni el historial reciben mensajes del diario o datos de usuarios.
    n = sum(linea.startswith("{") for linea in salida.splitlines())
    if not n:
        return "No vi errores de Jellyfin en los registros accesibles de la última hora."
    return f"Vi {'al menos ' if n == 20 else ''}{n} registros de error de Jellyfin en la última hora."


def estado_arr(config):
    salida, error = _consulta(config, "arr")
    if error:
        return error
    estados = [s for s in salida.splitlines() if s in ESTADOS_DOCKER]
    if not estados:
        return "No encontré contenedores con la etiqueta de proyecto arr-stack."
    return f"De {len(estados)} contenedores del proyecto arr-stack, {estados.count('running')} están corriendo."


def reiniciar_confirmado(config):
    """Solo se llama desde el turno local de confirmación. Nunca se reintenta un cambio."""
    if config.get("servidor_reinicio_activo") is not True or config.get("servidor_protocolo") != "restringido":
        return "El reinicio remoto está desactivado. Podés consultar el estado de Jellyfin."
    _, error = _consulta(config, "reiniciar")
    return error or "El servidor aceptó el reinicio. " + estado_jellyfin(config)
