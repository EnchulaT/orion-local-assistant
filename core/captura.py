"""J14: captura de pantalla SOLO bajo petición, sin guardar nada en disco.

`grim -` entrega el PNG por la salida estándar y vive en memoria: no hay archivo que borrar, ni carpeta de
capturas, ni hilo que repita la captura. Cada llamada es una captura puntual de la pantalla activa y exige
que el permiso esté concedido (`captura_permitida` en la configuración, apagado por defecto). La visión
retirada el 2026-12-12 (`ver_pantalla`, gemma4) NO se restaura: `rutas_presentes()` comprueba qué hay hoy.
"""
import os
import shutil
import subprocess


class CapturaNoPermitida(PermissionError):
    pass


class CapturaFallo(RuntimeError):
    pass


def rutas_presentes(which=shutil.which, entorno=os.environ):
    """Qué hay disponible ahora para capturar y leer la pantalla, y qué funciones retiradas siguen ausentes."""
    return {"grim": bool(which("grim")), "wayland": bool(entorno.get("WAYLAND_DISPLAY")),
            "tesseract": bool(which("tesseract")), "ver_pantalla_retirado": not _tool_registrado("ver_pantalla")}


def _tool_registrado(nombre):
    try:
        import tools
        return nombre in tools.registry._HANDLERS
    except Exception:
        return False


def capturar(config, ejecutar=subprocess.run, which=shutil.which):
    """PNG (bytes) de la pantalla activa. CapturaNoPermitida si el permiso no está; CapturaFallo si grim no puede."""
    if not config.get("captura_permitida", False):
        raise CapturaNoPermitida("la captura de pantalla no está permitida en la configuración")
    if not which("grim"):
        raise CapturaFallo("grim no está instalado")
    try:
        p = ejecutar(["grim", "-t", "png", "-"], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CapturaFallo(type(exc).__name__) from exc
    if p.returncode != 0 or not p.stdout.startswith(b"\x89PNG"):
        raise CapturaFallo("grim no devolvió una imagen")
    return p.stdout
