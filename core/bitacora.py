"""Historial local de turnos sin audio. El tablero solo lee registros completos."""
import json
import os
import threading
from datetime import datetime
from pathlib import Path

from core.recursos import procesos

_CANDADO = threading.Lock()


def guardar(ruta, registro):
    if not ruta:
        return
    try:
        destino = Path(ruta)
        destino.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        linea = json.dumps(registro, ensure_ascii=False, default=str) + "\n"
        with _CANDADO:
            fd = os.open(destino, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(linea)
    except (OSError, ValueError, TypeError) as exc:
        print(f"[BITÁCORA] No pude guardar el turno ({type(exc).__name__}).", flush=True)


def ultimos(ruta, cantidad=80):
    """Lectura acotada incluso después de meses de uso."""
    if not ruta:
        return []
    try:
        with open(ruta, "rb") as f:
            longitud = f.seek(0, os.SEEK_END)
            f.seek(max(0, longitud - 2**20))
            lineas = f.read().splitlines()
    except OSError:
        return []
    salida = []
    for linea in reversed(lineas):
        try:
            dato = json.loads(linea)
        except ValueError:
            continue
        if isinstance(dato, dict):
            salida.append(dato)
            if len(salida) >= cantidad:
                break
    return salida


def registro(latencia, origen, texto, motor, estado, acciones, disparo=None):
    ram = procesos()
    return {
        "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
        "origen": origen, "texto": texto, "motor": motor, "estado": estado,
        "ruta": latencia.ruta, "ms": latencia.deltas_ms(), "acciones": acciones,
        "despertar": disparo, "procesos": ram,
        "rss_mib": round(sum(p["rss_mib"] for p in ram), 1),
    }
