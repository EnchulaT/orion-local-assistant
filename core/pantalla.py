"""Captura de la pantalla para que BMO la vea (con el modelo de visión).

Usa `grim` (Wayland) sobre el monitor activo de Hyprland, y la reduce a `lado` px (896: con
gemma4:e2b el primer token sale en ~5 s; a 1280 px tardaba ~15 s). La imagen queda en
$XDG_RUNTIME_DIR (memoria, solo tu usuario) y se reemplaza en cada captura: tu pantalla no sale
del computador.
"""
import json
import os
import subprocess

from PIL import Image

LADO = 896


def _monitor_activo():
    try:
        salida = subprocess.run(["hyprctl", "monitors", "-j"], capture_output=True, text=True, timeout=2).stdout
        return next((m["name"] for m in json.loads(salida) if m.get("focused")), None)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def ruta_captura():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "bmo-pantalla.png")


def capturar(lado=LADO):
    """Ruta de la captura reducida, o None si no se pudo (sin grim o fuera de Wayland)."""
    ruta = ruta_captura()
    monitor = _monitor_activo()
    cmd = ["grim", "-l", "1"] + (["-o", monitor] if monitor else []) + [ruta]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=5)
        imagen = Image.open(ruta)
        imagen.thumbnail((lado, lado))
        imagen.save(ruta)
        return ruta
    except (OSError, subprocess.SubprocessError) as e:
        print(f"[PANTALLA] No pude capturar la pantalla: {e}", flush=True)
        return None
