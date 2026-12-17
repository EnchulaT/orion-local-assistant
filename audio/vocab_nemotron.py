"""Palabras personalizadas para Nemotron (C07): tokenización compatible con su vocabulario.

El export de sherpa-onnx no trae el modelo BPE, así que las palabras clave se dan ya partidas en
las piezas de `tokens.txt` (una por palabra, con `▁` al inicio) y `modeling_unit="cjkchar"`. Solo
sirven con `decoding_method="modified_beam_search"`. Sin piezas para algún carácter, el término
se rechaza en lugar de adivinar.
"""
from pathlib import Path

INICIO = "▁"


def cargar_piezas(ruta_tokens):
    """{pieza: id} desde `tokens.txt` (líneas «pieza id»)."""
    piezas = {}
    for linea in Path(ruta_tokens).read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        pieza, _, idx = linea.rpartition(" ")
        if pieza:
            piezas[pieza] = int(idx)
    return piezas


def _segmentar(palabra, piezas):
    """Segmentación con el menor número de piezas (DP); la primera lleva `▁`."""
    cadena = INICIO + palabra
    n = len(cadena)
    mejor = [None] * (n + 1)
    mejor[0] = []
    for fin in range(1, n + 1):
        for ini in range(max(0, fin - 24), fin):
            if mejor[ini] is None or cadena[ini:fin] not in piezas:
                continue
            candidato = mejor[ini] + [cadena[ini:fin]]
            if mejor[fin] is None or len(candidato) < len(mejor[fin]):
                mejor[fin] = candidato
    return mejor[n]


def tokenizar_palabra(palabra, piezas):
    """Piezas de una palabra o None. Prueba tal cual y en minúsculas."""
    for variante in (palabra, palabra.lower()):
        if variante:
            seg = _segmentar(variante, piezas)
            if seg:
                return seg
    return None


def tokenizar(termino, piezas):
    """Piezas de un término de una o varias palabras, o None si alguna no se puede partir."""
    resultado = []
    for palabra in termino.split():
        seg = tokenizar_palabra(palabra, piezas)
        if seg is None:
            return None
        resultado += seg
    return resultado or None


def escribir_palabras_clave(terminos, piezas, ruta, puntaje=2.0):
    """Escribe el archivo de palabras clave de sherpa. Devuelve (aceptadas, rechazadas).

    Con lista vacía (o sin ninguna aceptada) no crea el archivo.
    """
    aceptadas, rechazadas, lineas = [], [], []
    for t in terminos:
        seg = tokenizar(t, piezas)
        if seg is None:
            rechazadas.append(t)
        else:
            aceptadas.append(t)
            lineas.append(f"{' '.join(seg)} :{puntaje:g}")
    if lineas:
        Path(ruta).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return aceptadas, rechazadas


def transcribir_con_palabras(modelo_dir, wav, ruta_palabras, puntaje=None, caminos=4, idioma="es", hilos=4):
    """Transcribe un WAV con búsqueda beam y las palabras clave de `ruta_palabras` (o sin ellas si es None)."""
    import numpy as np
    import sherpa_onnx
    from audio.stt_nemotron import FRECUENCIA, leer_wav_mono
    d = Path(modelo_dir)
    extra = {"hotwords_file": str(ruta_palabras), "modeling_unit": "cjkchar"} if ruta_palabras else {}
    if puntaje is not None and ruta_palabras:
        extra["hotwords_score"] = float(puntaje)
    r = sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(d / "tokens.txt"), encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
        joiner=str(d / "joiner.int8.onnx"), num_threads=hilos, decoding_method="modified_beam_search",
        max_active_paths=caminos, **extra)
    muestras, sr = leer_wav_mono(wav)
    s = r.create_stream()
    s.set_option("language", idioma)
    s.accept_waveform(sr, muestras)
    s.accept_waveform(sr, np.zeros(int(sr * 0.8), np.float32))
    s.input_finished()
    while r.is_ready(s):
        r.decode_stream(s)
    return (r.get_result(s) or "").strip()
