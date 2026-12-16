"""Muestra la dirección del teléfono. Solo emite un certificado si se pide explícitamente."""
import argparse
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.config import load_config
from remoto import tailscale


def emitir(dominio, autorizacion="normal"):
    if not dominio:
        raise RuntimeError("Este equipo no tiene nombre DNS de Tailscale")
    prefijo = {"normal": [], "sudo": ["sudo", "-n"], "escritorio": ["pkexec", "--disable-internal-agent"]}[autorizacion]
    # Solo el cliente oficial necesita permiso para la emisión. El dueño de los archivos
    # siempre es el usuario y el PEM nunca pasa por argumentos, registros o el terminal.
    r = subprocess.run([*prefijo, "/usr/bin/tailscale", "cert", "--cert-file", "-", "--key-file", "-",
                        "--min-validity", "336h", dominio], capture_output=True, timeout=180)
    if r.returncode:
        error = r.stderr.decode(errors="replace").splitlines()
        raise RuntimeError(error[0].replace(dominio, "[equipo]")[:200] if error else "Tailscale no emitió el certificado")
    cadena = re.findall(rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", r.stdout, re.S)
    llave = re.search(rb"-----BEGIN ([A-Z ]*PRIVATE KEY)-----.*?-----END \1-----", r.stdout, re.S)
    if not cadena or not llave:
        raise RuntimeError("El cliente de Tailscale no devolvió el certificado completo")
    tailscale.CARPETA.mkdir(mode=0o700, parents=True, exist_ok=True)
    ruta = Path(tempfile.mkdtemp(prefix="cert-", dir=tailscale.CARPETA))
    cert, clave = ruta / "orion.crt", ruta / "orion.key"
    # Una carpeta por versión. Nunca se sobrescribe material anterior.
    clave.write_bytes(llave.group(0) + b"\n")
    cert.write_bytes(b"\n".join(cadena) + b"\n")
    clave.chmod(0o600)
    cert.chmod(0o600)
    tailscale.validar(cert, clave, dominio)


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--emitir", action="store_true", help="publica el nombre DNS en transparencia de certificados")
    ap.add_argument("--autorizacion", choices=["normal", "sudo", "escritorio"], default="normal",
                    help="permiso para el cliente de Tailscale si el daemon lo exige")
    ap.add_argument("--sin-direccion", action="store_true", help="omite la dirección del equipo en la salida")
    args = ap.parse_args()
    ip, _, dominio = tailscale.equipo()
    if args.emitir:
        emitir(dominio, args.autorizacion)
    par = tailscale.archivos(dominio)
    if par:
        print("Certificado de Tailscale y clave privada verificados.")
        subprocess.run(["openssl", "x509", "-in", str(par[0]), "-noout", "-enddate"], check=True)
    else:
        print("Sin certificado emitido. Orión usará el certificado local.")
    if not args.sin_direccion:
        cfg = load_config(Path(__file__).resolve().parents[1] / "config.json")
        print(f"https://{dominio if par else ip}:{cfg['remoto_puerto']}/")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
        sys.exit(str(exc))
