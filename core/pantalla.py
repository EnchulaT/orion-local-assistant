"""J15: leer la pantalla SIN modelo de visión cuando basta con texto.

Orden de intentos (cada uno más caro que el anterior):
1. **accesible**: título y clase de la ventana activa (Hyprland). Gratis, sin capturar nada.
2. **ocr**: captura puntual (J14) + `tesseract` local (spa+eng). Solo si el permiso de captura está concedido.
3. **vision**: se pide un modelo visual (J16) únicamente cuando el OCR no sacó texto útil (una foto, un
   diagrama, una pantalla casi vacía). Este módulo NO carga ningún modelo: devuelve `necesita_vision=True`.
`leer` recibe sus dependencias por parámetro para probar con pantallas sintéticas.
"""
import json
import subprocess
from dataclasses import dataclass

from core import captura, hyprland

MIN_PALABRAS = 8          # menos que esto = el OCR no basta
MIN_ALFA = 0.6            # fracción de caracteres alfabéticos para descartar ruido de OCR


@dataclass
class Lectura:
    fuente: str               # accesible | ocr | vision
    texto: str
    necesita_vision: bool = False
    detalle: str = ""


def accesible(leer=hyprland._hyprctl):
    """«clase — título» de la ventana activa, o ''."""
    try:
        v = json.loads(leer("activewindow", "-j") or "{}")
    except ValueError:
        return ""
    if not isinstance(v, dict) or not v.get("class"):
        return ""
    return f"{v.get('class')} — {v.get('title', '')}".strip(" —")


def ocr(png, ejecutar=subprocess.run, idiomas="spa+eng"):
    try:
        p = ejecutar(["tesseract", "stdin", "stdout", "-l", idiomas], input=png, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return p.stdout.decode("utf-8", "replace").strip() if p.returncode == 0 else ""


def util(texto):
    """¿El texto del OCR sirve, o es ruido? Suficientes palabras y mayoría de letras."""
    palabras = texto.split()
    if len(palabras) < MIN_PALABRAS:
        return False
    sin_espacios = [c for c in texto if not c.isspace()]
    return bool(sin_espacios) and sum(c.isalpha() for c in sin_espacios) / len(sin_espacios) >= MIN_ALFA


def leer(config, pregunta_visual=False, leer_hypr=hyprland._hyprctl, capturar=captura.capturar, ejecutar=subprocess.run):
    """La lectura más barata que alcance. `pregunta_visual`: el usuario pide describir imágenes/diagramas (no
    solo leer), así que el texto no basta y se pasa directo a visión."""
    titulo = accesible(leer_hypr)
    if pregunta_visual:
        return Lectura("vision", titulo, True, "la pregunta es sobre la imagen, no sobre el texto")
    try:
        png = capturar(config)
    except captura.CapturaNoPermitida:
        return Lectura("accesible", titulo, False, "sin permiso de captura: solo el título de la ventana")
    except captura.CapturaFallo as exc:
        return Lectura("accesible", titulo, False, f"no pude capturar ({exc})")
    texto = ocr(png, ejecutar)
    if util(texto):
        return Lectura("ocr", texto, False, f"{len(texto.split())} palabras")
    return Lectura("vision", titulo or texto, True, "el OCR no sacó texto útil")
