"""Tablero limitado al propio portátil: solo lectura salvo la revisión de recuerdos (J03)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import agenda_vista as av
from core import memoria_tipos as mt
from core import transcripciones as tr
from core.bitacora import ultimos
from core.recursos import procesos

RAIZ = Path(__file__).parent


class Tablero:
    def __init__(self, puerto, ruta, trabajos=None, memoria=None, transcripciones=None, agenda=None):
        self.puerto, self.ruta, self.trabajos, self.memoria = puerto, ruta, trabajos, memoria
        self.transcripciones, self.agenda = transcripciones, agenda

    def _turnos(self):
        salida = []
        for t in ultimos(self.ruta):
            t = dict(t)
            t["id"] = tr.id_turno(t)
            if self.transcripciones:
                t["version"], t["texto_corregido"] = tr.actual(t["id"], self.transcripciones)
            salida.append(t)
        return salida

    def corregir_transcripcion(self, turno_id, version, texto):
        if not self.transcripciones:
            raise KeyError("sin transcripciones")
        original = next((t.get("texto", "") for t in ultimos(self.ruta) if tr.id_turno(t) == turno_id), None)
        if original is None:
            raise KeyError(turno_id)
        nueva = tr.corregir(turno_id, original, texto, version, self.transcripciones)
        return {"ok": True, "version": nueva}

    def datos(self):
        return {"turnos": self._turnos(), "procesos": procesos(),
                "trabajos": self.trabajos.recientes() if self.trabajos else [],
                "recuerdos": mt.revisables(self.memoria) if self.memoria else [],
                "memoria_version": mt.version(self.memoria) if self.memoria else 0,
                "agenda": av.listar(self.agenda) if self.agenda else []}

    def editar_agenda(self, ident, version, cambios):
        if not self.agenda:
            raise KeyError("sin agenda")
        return {"ok": True, "fila": av.editar(self.agenda, ident, version, cambios)}

    def accion_trabajo(self, ident, accion):
        """R03: cancelar (detiene lo que no empezó; si ya corre, descarta su resultado) o descartar el resultado
        de uno terminado. Devuelve qué pasó de verdad."""
        if not self.trabajos:
            raise KeyError("sin cola de trabajos")
        ident = int(ident)
        if accion == "cancelar":
            r = self.trabajos.cancelar_detallado(ident)
            if r["resultado"] == "no_existe":
                raise KeyError(f"no existe el trabajo {ident}")
            return {"ok": True, **r}
        if accion == "descartar":
            if self.trabajos.consultar(ident) is None:
                raise KeyError(f"no existe el trabajo {ident}")
            return {"ok": True, "resultado": "descartado" if self.trabajos.descartar_resultado(ident) else "sin_resultado"}
        raise ValueError("acción desconocida")

    def corregir_recuerdo(self, hecho_id, texto):
        if not self.memoria:
            raise KeyError("sin memoria")
        mt.corregir(int(hecho_id), texto, self.memoria, autor="tablero")
        return {"ok": True, "memoria_version": mt.version(self.memoria)}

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

            def do_POST(self):
                host = f"127.0.0.1:{self.server.server_port}"
                # Escribir exige Origin presente y propio (un sitio ajeno no puede editar la memoria) y JSON.
                if (self.headers.get("Host") != host or self.headers.get("Origin") != f"http://{host}"
                        or self.headers.get("Content-Type", "").split(";")[0] != "application/json"):
                    return self.send_error(403)
                if self.path not in ("/recuerdo", "/transcripcion", "/agenda", "/trabajo"):
                    return self.send_error(404)
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if n > 4096:
                        return self.send_error(413)
                    carga = json.loads(self.rfile.read(n))
                    if self.path == "/recuerdo":
                        respuesta, codigo = tablero.corregir_recuerdo(carga["id"], carga["texto"]), 200
                    elif self.path == "/trabajo":
                        respuesta, codigo = tablero.accion_trabajo(carga["id"], carga["accion"]), 200
                    elif self.path == "/agenda":
                        respuesta, codigo = tablero.editar_agenda(carga["id"], carga["version"], carga["cambios"]), 200
                    else:
                        respuesta, codigo = tablero.corregir_transcripcion(carga["id"], carga["version"], carga["texto"]), 200
                except (tr.VersionVieja, av.VersionVieja) as exc:
                    respuesta, codigo = {"ok": False, "error": str(exc)}, 409
                except (ValueError, KeyError, TypeError) as exc:
                    respuesta, codigo = {"ok": False, "error": str(exc)}, 400
                cuerpo = json.dumps(respuesta, ensure_ascii=False).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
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
