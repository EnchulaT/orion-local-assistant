#!/usr/bin/env python3
"""Órdenes de teclado para BMO por un socket Unix (reemplazan Enter/Espacio de la ventana tkinter,
que ya no tiene foco).

- `ServidorControl` corre dentro de agent.py: escucha en `$XDG_RUNTIME_DIR/bmo-control.sock` y llama
  al manejador de cada orden.
- Como comando, lo llaman los atajos de Hyprland (cara/hyprland.conf):
      python3 cara/control.py ptt | interrumpir | esconder

Solo usa la biblioteca estándar: sirve con el Python del sistema y con el del venv.
"""
import os
import socket
import sys
import threading
from pathlib import Path

ORDENES = ("ptt", "interrumpir", "esconder")


def ruta_socket():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/bmo-{os.getuid()}"
    return Path(base) / "bmo-control.sock"


class ServidorControl:
    """Hilo que recibe órdenes de una línea y llama `manejadores[orden]()`."""

    def __init__(self, manejadores, ruta=None):
        self.manejadores = manejadores
        self.ruta = Path(ruta) if ruta else ruta_socket()
        self._sock = None
        self._hilo = None

    def iniciar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        if self.ruta.exists():
            self.ruta.unlink()  # socket viejo de una ejecución anterior
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(self.ruta))
        os.chmod(self.ruta, 0o600)
        self._sock.listen(4)
        self._hilo = threading.Thread(target=self._bucle, name="control-bmo", daemon=True)
        self._hilo.start()
        return self

    def _bucle(self):
        while self._sock is not None:
            try:
                con, _ = self._sock.accept()
            except OSError:
                return
            with con:
                con.settimeout(1.0)
                try:
                    orden = con.recv(64).decode("utf-8", "replace").strip()
                except OSError:
                    continue
            manejador = self.manejadores.get(orden)
            if manejador is None:
                print(f"[CONTROL] Orden desconocida: {orden!r}", flush=True)
                continue
            print(f"[CONTROL] {orden}", flush=True)
            try:
                manejador()
            except Exception as e:  # una orden que falla no tumba el hilo
                print(f"[CONTROL] Falló {orden}: {e}", flush=True)

    def cerrar(self):
        sock, self._sock = self._sock, None
        if sock is not None:
            sock.close()
        try:
            self.ruta.unlink()
        except OSError:
            pass


def enviar(orden, ruta=None):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        s.connect(str(ruta or ruta_socket()))
        s.sendall(orden.encode())


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ORDENES:
        sys.exit(f"Uso: {sys.argv[0]} {' | '.join(ORDENES)}")
    try:
        enviar(sys.argv[1])
    except OSError as e:
        sys.exit(f"BMO no está corriendo ({e}).")
