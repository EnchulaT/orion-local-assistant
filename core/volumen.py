"""Volumen del computador por `wpctl` (PipeWire), siempre sobre la salida predeterminada de ESE momento
(`@DEFAULT_AUDIO_SINK@`): si cambias de parlantes a auriculares, el siguiente cambio actúa sobre los nuevos.
Lee antes y después para confirmar el nivel real. `ejecutar(*args) -> str` es inyectable para probar.
"""
import re
import subprocess
from dataclasses import dataclass

SALIDA = "@DEFAULT_AUDIO_SINK@"
MAXIMO = 100          # sin amplificar por encima del 100 %: distorsiona y sube el eco


def _wpctl(*args):
    try:
        r = subprocess.run(["wpctl", *args], capture_output=True, text=True, timeout=2)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


@dataclass
class Nivel:
    porcentaje: int
    silenciado: bool


def leer(ejecutar=_wpctl):
    """Nivel actual de la salida, o None si no se puede leer."""
    m = re.search(r"Volume:\s*([0-9.]+)(\s*\[MUTED\])?", ejecutar("get-volume", SALIDA) or "")
    if not m:
        return None
    return Nivel(round(float(m.group(1)) * 100), bool(m.group(2)))


def _resultado(estado, antes, despues, texto):
    return estado, antes, despues, texto


def poner(porcentaje, ejecutar=_wpctl):
    """Fija el volumen. → (estado, antes, después, mensaje); estado ∈ ok | limitado | sin_audio | fallo.
    Un valor fuera de 0–MAXIMO se recorta («limitado») y se dice."""
    antes = leer(ejecutar)
    if antes is None:
        return "sin_audio", None, None, "No puedo leer el volumen: no veo la salida de audio."
    try:
        pedido = float(porcentaje)
    except (TypeError, ValueError):
        return "fallo", antes, antes, "No entendí qué volumen poner."
    n = int(max(0, min(MAXIMO, round(pedido))))
    ejecutar("set-volume", SALIDA, f"{n / 100:.2f}")
    if n > 0 and antes.silenciado:
        ejecutar("set-mute", SALIDA, "0")
    despues = leer(ejecutar)
    if despues is None or abs(despues.porcentaje - n) > 1:
        return "fallo", antes, despues, "No logré cambiar el volumen."
    estado = "limitado" if n != round(pedido) else "ok"
    aviso = f" (el máximo es {MAXIMO}%)" if n < round(pedido) else ""
    return estado, antes, despues, f"Volumen al {despues.porcentaje}%{aviso}."


def cambiar(delta, ejecutar=_wpctl):
    """Sube o baja `delta` puntos desde el nivel real."""
    actual = leer(ejecutar)
    if actual is None:
        return "sin_audio", None, None, "No puedo leer el volumen: no veo la salida de audio."
    return poner(actual.porcentaje + delta, ejecutar)


def silenciar(activar=True, ejecutar=_wpctl):
    antes = leer(ejecutar)
    if antes is None:
        return "sin_audio", None, None, "No puedo leer el volumen: no veo la salida de audio."
    ejecutar("set-mute", SALIDA, "1" if activar else "0")
    despues = leer(ejecutar)
    if despues is None or despues.silenciado != activar:
        return "fallo", antes, despues, "No pude cambiar el silencio."
    return "ok", antes, despues, "Silenciado." if activar else f"Sonido activado al {despues.porcentaje}%."
