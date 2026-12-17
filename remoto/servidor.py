"""Acceso de voz y texto por HTTPS en la IPv4 de Tailscale. Sin respaldo en la LAN."""
import base64
import hashlib
import io
import json
import ssl
import subprocess
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from remoto import tailscale

RAIZ = Path(__file__).resolve().parents[1]
PAGINA = Path(__file__).with_name("index.html")
CARPETA_CERT = RAIZ / "cache_remoto"
MAX_BYTES = 10 * 1024 * 1024


ESTATICOS = ("index.html", "celular.css", "celular.js", "orion.svg")


def version_estaticos():
    """Huella de los archivos de la página: si algo cambia, el service worker cambia y los celulares se actualizan."""
    h = hashlib.sha256()
    for nombre in ESTATICOS:
        h.update((PAGINA.with_name(nombre)).read_bytes())
    h.update(MANIFIESTO_JSON.encode())
    return h.hexdigest()[:12]


def service_worker():
    return PAGINA.with_name("sw.js").read_text(encoding="utf-8").replace("__VERSION__", version_estaticos()).encode()


MANIFIESTO = {"name": "Orión", "short_name": "Orión", "start_url": "/", "scope": "/", "lang": "es",
              "display": "standalone", "theme_color": "#111827", "background_color": "#111827",
              "icons": [{"src": "/orion.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]}
MANIFIESTO_JSON = json.dumps(MANIFIESTO, ensure_ascii=False, sort_keys=True)


def certificado(ip):
    """(cert, clave) autofirmados para `ip`; se crean una vez (válidos 10 años)."""
    CARPETA_CERT.mkdir(mode=0o700, exist_ok=True)
    cert, clave = CARPETA_CERT / f"cert-{ip}.pem", CARPETA_CERT / f"clave-{ip}.pem"
    if not cert.exists() or not clave.exists():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                        "-keyout", str(clave), "-out", str(cert), "-subj", "/CN=asistente-local",
                        "-addext", f"subjectAltName=IP:{ip},IP:127.0.0.1"],
                       check=True, capture_output=True)
        clave.chmod(0o600)
    return cert, clave


def a_wav16k(datos):
    """Convierte en memoria y limita protocolos, duración y tiempo de conversión."""
    return subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-protocol_whitelist", "pipe", "-i", "pipe:0",
         "-t", "30", "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"],
        input=datos, timeout=12, check=True, capture_output=True).stdout


def wav_bytes(audio_int16, tasa):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(tasa))
        w.writeframes(audio_int16.tobytes())
    return buf.getvalue()


class Servidor:
    """`atender(texto) -> respuesta` y `transcribir(bytes_wav) -> texto` los pone el agente;
    `sintetizar(texto) -> (audio_int16, tasa) | None` también (None = sin audio, solo texto)."""

    def __init__(self, puerto, atender, transcribir, sintetizar, autorizados=()):
        self.autorizados = autorizados
        self._en_curso = threading.BoundedSemaphore(1)
        self.puerto = int(puerto)
        self.atender, self.transcribir, self.sintetizar = atender, transcribir, sintetizar
        self.httpd = None
        self.sincronizacion = None     # J18: core.sincronizacion.Servidor (lo pone el agente); None = sin sincronizar

    def responder(self, oido, voz=True):
        respuesta = self.atender(oido) if oido else ""
        cuerpo = {"oido": oido or "", "respuesta": respuesta or ""}
        if respuesta and voz:
            try:
                audio = self.sintetizar(respuesta)
                if audio is not None and len(audio[0]):
                    cuerpo["audio"] = base64.b64encode(wav_bytes(*audio)).decode()
            except Exception as e:
                print(f"[REMOTO] Sin audio para la respuesta: {e}", flush=True)
        return cuerpo

    def iniciar(self):
        ip, usuario, dominio = tailscale.equipo()
        par = tailscale.archivos(dominio)
        nombre = dominio if par else ip
        cert, clave = par or certificado(ip)
        servidor = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
                datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo, ensure_ascii=False).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(datos)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", "default-src 'self'; media-src 'self' data: blob:; "
                                 "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
                self.send_header("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
                self.end_headers()
                self.wfile.write(datos)

            def _permitido(self):
                host = f"{nombre}:{servidor.httpd.server_port}"
                direccion = self.client_address[0]
                if (self.headers.get("Host") != host or self.headers.get("Origin", "https://" + host) != "https://" + host
                        or not tailscale.es_par(direccion, usuario, servidor.autorizados)):
                    self._enviar(403, {"error": "acceso restringido"})
                    return False
                return True

            def do_GET(self):
                if not self._permitido():
                    return
                if self.path == "/manifest.webmanifest":
                    return self._enviar(200, MANIFIESTO, "application/manifest+json")
                if self.path == "/sw.js":
                    return self._enviar(200, service_worker(), "text/javascript; charset=utf-8")
                if self.path in ("/celular.js", "/celular.css"):
                    mime = "text/javascript" if self.path.endswith(".js") else "text/css"
                    return self._enviar(200, PAGINA.with_name(self.path[1:]).read_bytes(), mime + "; charset=utf-8")
                if self.path == "/orion.svg":
                    return self._enviar(200, PAGINA.with_name("orion.svg").read_bytes(), "image/svg+xml")
                if self.path in ("/", "/index.html"):
                    self._enviar(200, PAGINA.read_bytes(), "text/html; charset=utf-8")
                else:
                    self._enviar(404, {"error": "no existe"})

            def _sincronizar(self, datos):
                """J18: operaciones del celular (por id y versión) → resultados y lo nuevo desde `desde`. El efecto de
                crear (un recordatorio, un encargo) ocurre una sola vez en el portátil, aunque la operación se reenvíe."""
                sync = servidor.sincronizacion
                if sync is None:
                    return self._enviar(404, {"error": "sin sincronización"})
                try:
                    peticion = json.loads(datos)
                except (ValueError, RecursionError):
                    return self._enviar(400, {"error": "JSON inválido"})
                ops = peticion.get("operaciones") if isinstance(peticion, dict) else None
                desde = peticion.get("desde", 0) if isinstance(peticion, dict) else 0
                if (not isinstance(ops, list) or len(ops) > 50 or not isinstance(desde, int)
                        or not all(isinstance(o, dict) and isinstance(o.get("op_id"), str) and 0 < len(o["op_id"]) <= 64
                                   and o.get("accion") in ("crear", "cambiar", "borrar") for o in ops)):
                    return self._enviar(400, {"error": "operaciones inválidas"})
                resultados = sync.aplicar(ops)
                return self._enviar(200, {"resultados": resultados, "cambios": sync.cambios_desde(desde)})

            def do_POST(self):
                if not self._permitido():
                    return
                formatos = {"/texto": {"application/json"}, "/sincronizar": {"application/json"},
                            "/audio": {"audio/webm", "audio/ogg", "audio/mp4", "application/octet-stream", "audio/wav"}}
                if self.path not in formatos:
                    return self._enviar(404, {"error": "no existe"})
                if self.headers.get_content_type() not in formatos[self.path]:
                    return self._enviar(415, {"error": "formato no admitido"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = 0
                limite = 16384 if self.path == "/texto" else 65536 if self.path == "/sincronizar" else MAX_BYTES
                if n <= 0 or n > limite or self.headers.get("Transfer-Encoding"):
                    return self._enviar(400, {"error": "tamaño no admitido"})
                if not servidor._en_curso.acquire(blocking=False):
                    return self._enviar(429, {"error": "Hay una solicitud en curso."})
                try:
                    datos = self.rfile.read(n)
                    if len(datos) != n:
                        return self._enviar(400, {"error": "solicitud incompleta"})
                    if self.path == "/sincronizar":
                        return self._sincronizar(datos)
                    if self.path == "/texto":
                        try:
                            peticion = json.loads(datos)
                        except (ValueError, RecursionError):
                            return self._enviar(400, {"error": "JSON inválido"})
                        texto = peticion.get("texto") if isinstance(peticion, dict) else None
                        if not isinstance(texto, str) or not 1 <= len(texto.strip()) <= 2000:
                            return self._enviar(400, {"error": "texto inválido"})
                        texto = texto.strip()
                    else:
                        try:
                            wav = a_wav16k(datos)
                        except subprocess.SubprocessError:
                            return self._enviar(400, {"error": "No pude leer el audio."})
                        texto = servidor.transcribir(wav)
                    return self._enviar(200, servidor.responder(texto, self.headers.get("X-Orion-Voz", "1") == "1"))
                except (BrokenPipeError, ConnectionError, TimeoutError):
                    return
                except Exception as e:
                    print(f"[REMOTO] Error ({type(e).__name__})", flush=True)
                    self._enviar(500, {"error": "No pude procesar la solicitud."})
                finally:
                    servidor._en_curso.release()

        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(cert, clave)

        class HTTPS(ThreadingHTTPServer):
            # Un teléfono lento no bloquea el despacho del resto de las conexiones.
            def get_request(self):
                conexion, direccion = super().get_request()
                conexion.settimeout(15)
                return contexto.wrap_socket(conexion, server_side=True, do_handshake_on_connect=False), direccion

        self.httpd = HTTPS((ip, self.puerto), Manejador)
        self.url = f"https://{nombre}:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"[REMOTO] Desde el celular (Tailscale): {self.url}", flush=True)
        return self

    def detener(self):
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
