"""Tablero de solo lectura limitado al propio portátil."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.bitacora import ultimos
from core.recursos import procesos

RAIZ = Path(__file__).parent


class Tablero:
    def __init__(self, puerto, ruta, trabajos=None):
        self.puerto, self.ruta, self.trabajos = puerto, ruta, trabajos

    def datos(self):
        return {"turnos": ultimos(self.ruta), "procesos": procesos(),
                "trabajos": self.trabajos.recientes() if self.trabajos else []}

    def iniciar(self):
        tablero = self

        class Vista(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                host = f"127.0.0.1:{self.server.server_port}"
                if self.headers.get("Host") != host or self.headers.get("Origin", f"http://{host}") != f"http://{host}":
                    return self.send_error(403)
                if self.path == "/datos":
                    cuerpo = json.dumps(tablero.datos(), ensure_ascii=False).encode()
                    tipo = "application/json"
                elif self.path in ("/", "/tablero.js", "/tablero.css"):
                    nombre = "tablero.html" if self.path == "/" else self.path[1:]
                    cuerpo = (RAIZ / nombre).read_bytes()
                    tipo = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}[Path(nombre).suffix]
                else:
                    return self.send_error(404)
                self.send_response(200)
                self.send_header("Content-Type", tipo + "; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", self.puerto), Vista)
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="tablero").start()
        print(f"[ORIÓN] Tablero en http://127.0.0.1:{self.httpd.server_port}", flush=True)
        return self

    def detener(self):
        self.httpd.shutdown()
        self.httpd.server_close()
