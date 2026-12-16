"""Comprobación manual. Solo OpenSSH recibe la contraseña, directamente desde el terminal."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from core.config import load_config
from core.servidor_casa import COMANDOS, ESTADOS_DOCKER, argumentos, destino

MARCA = "__ORION_ARR__"
FIN = "__ORION_FIN__"


def comprobacion(config):
    args = argumentos(config, "estado")
    if config.get("servidor_protocolo") == "restringido":
        estado = subprocess.run(args, capture_output=True, text=True, timeout=15, check=False)
        if estado.returncode == 255:
            return {"ssh": "sin acceso"}
        docker = subprocess.run(argumentos(config, "arr"), capture_output=True, text=True,
                                timeout=15, check=False)
        return resumen(estado.stdout, docker.stdout, docker.returncode == 0,
                       detalle_docker(docker.returncode, docker.stderr))
    args[args.index("BatchMode=yes")] = "BatchMode=no"
    args[1:1] = ["-o", "NumberOfPasswordPrompts=1", "-o", "ControlPersist=no"]
    # Solo se agrupan dos lecturas fijas. Nada de lo hablado entra en la orden remota.
    args[-1] = (COMANDOS["estado"] + f" && echo {MARCA} && " + COMANDOS["arr"] + f" && echo {FIN}")
    print("Orión · Comprobación de solo lectura en", destino(config), flush=True)
    print("Se consultará el estado de Jellyfin y del proyecto arr-stack.")
    print("Escribí tu contraseña únicamente en el aviso de OpenSSH. No se guarda.\n", flush=True)
    r = subprocess.run(args, capture_output=True, text=True, timeout=180, check=False)
    if r.returncode == 255:
        return {"ssh":"sin acceso"}
    estado, separador, docker = r.stdout.partition(MARCA)
    return resumen(estado, docker, bool(separador and FIN in docker), detalle_docker(r.returncode, r.stderr))


def detalle_docker(codigo, error):
    if codigo == 0:
        return "consultado"
    if codigo == 77 or "permission denied" in error.lower():
        return "sin permiso"
    if codigo == 127:
        return "comando no disponible"
    return "consulta incompleta"


def resumen(estado, docker, consultado, detalle):
    campos = {k: v for linea in estado.splitlines() for k, _, v in [linea.partition("=")]
              if k in {"LoadState", "ActiveState", "SubState"} and v.replace("-", "").isalpha() and len(v) <= 24}
    contenedores = [s for s in docker.splitlines() if s in ESTADOS_DOCKER]
    return {"ssh": "conectado", "jellyfin": campos, "docker_consultado": consultado, "docker": detalle,
            "contenedores": len(contenedores) if consultado else None,
            "en_marcha": contenedores.count("running") if consultado else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--informe", action="store_true", help="anota únicamente estados y recuentos en logs/orion")
    args = ap.parse_args()
    if not sys.stdin.isatty():
        sys.exit("Abrí este script en una terminal interactiva.")
    os.umask(0o077)
    try:
        resultado = comprobacion(load_config(RAIZ / "config.json"))
    except (subprocess.SubprocessError, ValueError, OSError):
        resultado = {"ssh":"consulta interrumpida"}
    print("\nSe cerró la conexión SSH.")
    print(json.dumps(resultado, indent=2, ensure_ascii=False), flush=True)
    if args.informe:
        carpeta = RAIZ / "logs" / "orion"
        carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (carpeta / f"estado-casa-{datetime.now():%Y%m%d-%H%M%S-%f}.json").open("x") as f:
            json.dump(resultado, f, ensure_ascii=False)
    print("\nPodés cerrar la ventana.", flush=True)


if __name__ == "__main__":
    main()
