"""Identidad del equipo y sus pares según el daemon local de Tailscale."""
import ipaddress
import json
import os
import re
import ssl
import subprocess
from pathlib import Path

RED = ipaddress.ip_network("100.64.0.0/10")
CARPETA = Path(__file__).resolve().parents[1] / "cache_remoto" / "tls-privado"


def _consulta(*args):
    return json.loads(subprocess.check_output(["tailscale", *args], timeout=4, stderr=subprocess.DEVNULL))


def equipo():
    estado = _consulta("status", "--json")
    yo = estado["Self"]
    ip = next((i for i in yo["TailscaleIPs"] if ipaddress.ip_address(i) in RED), None)
    usuario = yo.get("UserID")
    dominio = yo.get("DNSName", "").rstrip(".").lower()
    if estado["BackendState"] != "Running" or not ip or not usuario:
        raise RuntimeError("No hay una sesión personal de Tailscale activa")
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+\.ts\.net", dominio):
        dominio = ""
    return ip, usuario, dominio


def es_par(ip, usuario, autorizados=()):
    try:
        if (not usuario or ipaddress.ip_address(ip) not in RED or
                (autorizados and ip not in autorizados)):
            return False
        estado = _consulta("whois", "--json", ip)
        return bool(estado["Node"]["ID"] and estado["UserProfile"]["ID"] == usuario)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        return False


def validar(cert, clave, dominio):
    """Comprueba la clave, el nombre y la vigencia sin enviar datos por la red."""
    if clave.stat().st_mode & 0o077 or clave.stat().st_uid != os.getuid():
        raise RuntimeError("La clave de Orión debe pertenecer al usuario y tener modo 0600")
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(cert, clave)
    subprocess.run(["openssl", "x509", "-in", str(cert), "-checkend", "0", "-noout"],
                   check=True, capture_output=True, timeout=4)
    # -checkhost puede salir con 0 aun si no coincide. Comparar el SAN emitido para el equipo.
    san = subprocess.check_output(["openssl", "x509", "-in", str(cert), "-noout", "-ext", "subjectAltName"],
                                  text=True, timeout=4)
    if dominio not in re.findall(r"DNS:([^,\s]+)", san, re.I):
        raise RuntimeError("Nombre del certificado incorrecto")


def archivos(dominio):
    if not dominio or not CARPETA.is_dir():
        return None
    versiones = sorted(CARPETA.glob("*/orion.crt"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    for cert in versiones:
        clave = cert.with_suffix(".key")
        if not clave.exists():
            continue
        validar(cert, clave, dominio)
        return cert, clave
    return None
