"""Comprobaciones de LECTURA de servicios de la casa por HTTP (G14 Jellyfin, G15 servicios permitidos).

Solo GET, solo hacia direcciones privadas (LAN, Tailscale, localhost), con tiempo límite corto. Distingue
cuatro situaciones que antes se confundían: servicio caído (nadie escucha), tiempo agotado (no contesta),
acceso denegado (vivo pero la credencial no sirve) y error del propio servicio. Nunca reinicia ni escribe:
reiniciar es otra acción (core/servidor_casa) y exige confirmación explícita.
"""
import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

REDES = tuple(ipaddress.ip_network(r) for r in
              ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "100.64.0.0/10", "127.0.0.0/8"))


@dataclass
class Estado:
    estado: str            # disponible | caido | tiempo_agotado | acceso_denegado | error_servicio | no_permitido | no_configurado
    detalle: str = ""
    codigo: int | None = None

    @property
    def vivo(self):
        return self.estado in ("disponible", "acceso_denegado", "error_servicio")


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):      # una redirección podría sacar la petición de la LAN
        return None


def _abrir_real(solicitud, timeout):
    return urllib.request.build_opener(_SinRedireccion).open(solicitud, timeout=timeout)


def es_privada(url):
    """¿La URL apunta a una IP privada literal (o `localhost`)? Los nombres de dominio no se resuelven."""
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    if p.hostname == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(p.hostname)
    except ValueError:
        return False
    return any(ip in red for red in REDES)


def comprobar(url, token=None, timeout=4.0, abrir=_abrir_real):
    """GET de lectura a `url`. `token` va en la cabecera `X-Emby-Token` (la usan Jellyfin/Emby); nunca en la URL."""
    if not url:
        return Estado("no_configurado", "No hay dirección configurada.")
    if not es_privada(url):
        return Estado("no_permitido", "Solo consulto direcciones de la red de la casa.")
    cab = {"Accept": "application/json", "User-Agent": "orion-lectura"}
    if token:
        cab["X-Emby-Token"] = token
    try:
        with abrir(urllib.request.Request(url, headers=cab, method="GET"), timeout) as r:
            return Estado("disponible", "Responde.", getattr(r, "status", 200))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return Estado("acceso_denegado", "El servicio responde pero rechazó la credencial.", e.code)
        if e.code >= 500:
            return Estado("error_servicio", f"El servicio respondió con error {e.code}.", e.code)
        return Estado("disponible", f"Responde ({e.code}).", e.code)
    except (socket.timeout, TimeoutError):
        return Estado("tiempo_agotado", "No contestó a tiempo.")
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            return Estado("tiempo_agotado", "No contestó a tiempo.")
        return Estado("caido", "Nadie atiende en esa dirección.")
    except OSError:
        return Estado("caido", "No pude conectar con el servicio.")


FRASES = {"disponible": "{n} responde.", "caido": "{n} parece caído: nadie atiende en su dirección.",
          "tiempo_agotado": "{n} no contestó a tiempo.", "acceso_denegado": "{n} está encendido, pero rechazó mi credencial.",
          "error_servicio": "{n} respondió con un error.", "no_permitido": "No consulto {n}: no está en la red de la casa.",
          "no_configurado": "No tengo configurada la dirección de {n}."}


def decir(nombre, estado):
    return FRASES[estado.estado].format(n=nombre)


def jellyfin(config, token=None, abrir=_abrir_real):
    """G14: ¿responde Jellyfin? Sin credencial usa el endpoint público; con credencial, el autorizado."""
    base = (config.get("jellyfin_url") or "").rstrip("/")
    ruta = "/System/Info" if token else "/System/Info/Public"
    return comprobar(base + ruta if base else "", token, float(config.get("jellyfin_http_timeout_s", 4)), abrir)


# ---- G15: servicios domésticos de una lista permitida -------------------------------------------------
def _plegar(t):
    import re
    import unicodedata
    sin = "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", sin).strip()


def servicios_permitidos(config):
    """{nombre plegado: (nombre, url)} desde `servicios_casa` ({«Jellyfin»: «http://…»}) más `jellyfin_url`.
    Lo que no esté aquí no se consulta, diga lo que diga el pedido."""
    lista = dict(config.get("servicios_casa") or {})
    if config.get("jellyfin_url"):
        lista.setdefault("Jellyfin", config["jellyfin_url"].rstrip("/") + "/System/Info/Public")
    return {_plegar(n): (n, u) for n, u in lista.items() if isinstance(n, str) and isinstance(u, str)}


def estado_servicio(pedido, config, abrir=_abrir_real):
    """→ (nombre, Estado). Un nombre fuera de la lista da `no_permitido` sin abrir ninguna conexión."""
    permitidos = servicios_permitidos(config)
    clave = _plegar(pedido)
    if clave not in permitidos:
        return pedido.strip() or "ese servicio", Estado(
            "no_permitido", "No está en mi lista de servicios permitidos.")
    nombre, url = permitidos[clave]
    return nombre, comprobar(url, None, float(config.get("jellyfin_http_timeout_s", 4)), abrir)
