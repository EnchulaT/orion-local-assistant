"""Copia stdout/stderr en segmentos acotados y resume ráfagas nativas de ALSA."""
import os
import re
import sys
import time
from pathlib import Path

LIMITE = 4 * 1024 * 1024


def _lineas(entrada):
    """Conserva los retornos de carro de la consola y acota fragmentos sin separador."""
    pendiente = b""
    while bloque := entrada.read1(16384):
        partes = re.split(rb"(?<=\n)|(?<=\r)(?!\n)", pendiente + bloque)
        pendiente = partes.pop()
        yield from partes
        if len(pendiente) >= 16384:
            yield pendiente
            pendiente = b""
    if pendiente:
        yield pendiente


def registrar(entrada, ruta, consola=None, limite=LIMITE, intervalo=5):
    """Mantiene el archivo actual y dos anteriores. El productor debe tener una ruta propia."""
    ruta = Path(ruta)
    repeticiones = {}
    inicio = time.monotonic()
    def abrir():
        return open(ruta, "ab", opener=lambda nombre, flags: os.open(nombre, flags, 0o600))

    archivo = abrir()

    def escribir(datos):
        nonlocal archivo, consola
        if consola is not None:
            try:
                consola.write(datos)
                consola.flush()
            except BrokenPipeError:
                consola = None
        while datos:
            espacio = limite - archivo.tell()
            if espacio <= 0:
                archivo.close()
                anterior = Path(str(ruta) + ".1")
                if anterior.exists():
                    anterior.replace(str(ruta) + ".2")
                ruta.replace(anterior)
                archivo = abrir()
                espacio = limite
            archivo.write(datos[:espacio])
            datos = datos[espacio:]
        archivo.flush()

    def resumen():
        for causa, repetidas in repeticiones.items():
            if repetidas:
                escribir(b"[ALSA] " + str(repetidas).encode() + b" repeticiones: " + causa + b"\n")
        repeticiones.clear()

    try:
        for datos in _lineas(entrada):
            ahora = time.monotonic()
            if ahora - inicio >= intervalo:
                resumen()
                inicio = ahora
            causa = datos.strip()
            if causa.startswith(b"ALSA lib ") or (
                    causa.startswith(b"Expression '") and b"pa_linux_alsa.c" in causa):
                if causa in repeticiones:
                    repeticiones[causa] += 1
                    continue
                if len(repeticiones) >= 128:
                    resumen()
                repeticiones[causa] = 0
            escribir(datos)
        resumen()
    finally:
        archivo.close()


if __name__ == "__main__":
    os.umask(0o077)
    registrar(sys.stdin.buffer, sys.argv[1], sys.stdout.buffer if "--consola" in sys.argv else None)
