"""Servidor local del panel (solo 127.0.0.1). `./venv/bin/python -m panel_spotify`."""
import html
import json
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .api import CARPETA, Cliente, ErrorSpotify

# 8765 es del tablero principal de Orión (`tablero_puerto`): el panel NO puede compartirlo. Si cambias este puerto,
# registra la misma dirección de retorno (`http://127.0.0.1:<puerto>/callback`) en el panel de Spotify.
PUERTO_TABLERO = 8765
PUERTO = int(os.environ.get("ORION_SPOTIFY_PUERTO", "8766"))
REDIRECT = f"http://127.0.0.1:{PUERTO}/callback"
PAGINA = """<!doctype html><meta charset=utf-8><title>Panel de Spotify</title>
<body style="font:16px sans-serif;max-width:32rem;margin:2rem auto"><h1>Spotify</h1><p>%(msg)s</p>%(cuerpo)s"""


def crear_manejador(cliente):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _enviar(self, cuerpo, msg="", codigo=200, ubicacion=None):
            self.send_response(codigo)
            if ubicacion:
                self.send_header("Location", ubicacion)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write((PAGINA % {"msg": html.escape(msg), "cuerpo": cuerpo}).encode())

        def _inicio(self, msg=""):
            if not cliente.conectado():
                return self._enviar('<a href="/conectar">Conectar con Spotify</a>', msg)
            try:
                filas = "".join(
                    f'<li>{html.escape(d["nombre"])} ({html.escape(d["tipo"])}){" ▶" if d["activo"] else ""} '
                    f'<form method=post action=/transferir style=display:inline>'
                    f'<input type=hidden name=id value="{html.escape(d["id"])}"><button>Reproducir aquí</button></form></li>'
                    for d in cliente.dispositivos())
            except ErrorSpotify as e:
                return self._enviar('<a href="/conectar">Conectar con Spotify</a>', str(e))
            self._enviar(f"<ul>{filas or '<li>Sin dispositivos: abre Spotify en uno</li>'}</ul>"
                         '<form method=post action=/salir><button>Desconectar</button></form>', msg)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/conectar":
                return self._enviar("", "", 302, cliente.url_autorizacion())
            if u.path == "/callback":
                q = parse_qs(u.query)
                try:
                    cliente.completar(q.get("state", [""])[0], q.get("code", [""])[0])
                except ErrorSpotify as e:
                    return self._enviar('<a href="/">Volver</a>', str(e))
                return self._enviar("", "", 302, "/")
            self._inicio()

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            campos = parse_qs(self.rfile.read(n).decode())
            if self.path == "/salir":
                cliente.desconectar()
                return self._enviar("", "", 302, "/")
            if self.path == "/transferir":
                try:
                    cliente.transferir(campos.get("id", [""])[0])
                except ErrorSpotify as e:
                    return self._inicio(str(e))
                return self._enviar("", "", 302, "/")
            self._enviar("", "No existe", 404)
    return H


def _leer_client_id():
    """Acepta `client_id` como archivo o como carpeta con `client_id.txt` (o cualquier .txt)."""
    ruta = CARPETA / "client_id"
    if ruta.is_dir():
        archivos = [ruta / "client_id.txt", *sorted(ruta.glob("*.txt"))]
        ruta = next((a for a in archivos if a.is_file()), ruta)
    try:
        return ruta.read_text().strip()
    except OSError:
        return ""


def main():
    if PUERTO == PUERTO_TABLERO:
        print(f"El puerto {PUERTO} es el del tablero de Orión. Usa otro con ORION_SPOTIFY_PUERTO (por defecto 8766).")
        return 2
    client_id = os.environ.get("SPOTIFY_CLIENT_ID") or _leer_client_id()
    if not client_id:
        print(f"Falta el Client ID: ponlo en {CARPETA / 'client_id'} o en SPOTIFY_CLIENT_ID.")
        return 2
    cliente = Cliente(client_id, REDIRECT)
    srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), crear_manejador(cliente))
    print(f"Panel en http://127.0.0.1:{PUERTO}  (Ctrl+C para salir)")
    threading.Timer(0.5, lambda: webbrowser.open(f"http://127.0.0.1:{PUERTO}")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
