"""Vinculación voluntaria con OAuth de escritorio, PKCE y el llavero del sistema."""
import base64
import hashlib
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.google_lectura import ALCANCES, CLIENTE, TOKEN, SinCuenta, cliente, llavero


def desafio(verificador):
    return base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()


def vincular():
    datos = cliente()
    estado, verificador = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    respuestas = []

    class Retorno(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            partes = urlsplit(self.path)
            parametros = parse_qs(partes.query)
            if partes.path != "/" or not secrets.compare_digest(parametros.get("state", [""])[0].encode(), estado.encode()):
                return self.send_error(400)
            respuestas.append(parametros.get("code", [""])[0])
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Podés cerrar esta pestaña y volver a la terminal de Orión.".encode())

    with HTTPServer(("127.0.0.1", 0), Retorno) as servidor:
        servidor.timeout = 1
        retorno = f"http://127.0.0.1:{servidor.server_port}/"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": datos["client_id"], "redirect_uri": retorno, "response_type": "code",
            "scope": " ".join(ALCANCES), "access_type": "offline", "prompt": "consent", "state": estado,
            "code_challenge": desafio(verificador), "code_challenge_method": "S256"})
        if not webbrowser.open(url):
            raise SinCuenta("No se pudo abrir el navegador.")
        limite = time.monotonic() + 180
        while not respuestas and time.monotonic() < limite:
            servidor.handle_request()
    if not respuestas or not respuestas[0]:
        raise SinCuenta("No se recibió autorización.")
    r = requests.post(TOKEN, data={**datos, "grant_type": "authorization_code", "code": respuestas[0],
                                  "redirect_uri": retorno, "code_verifier": verificador},
                      timeout=10, allow_redirects=False)
    r.raise_for_status()
    resultado = r.json()
    if set(resultado.get("scope", "").split()) != set(ALCANCES):
        raise SinCuenta("Los permisos concedidos difieren de los solicitados.")
    llavero(datos["client_id"], resultado["refresh_token"])
    print("Gmail y Google Calendar vinculados en modo de lectura.")


if __name__ == "__main__":
    if not CLIENTE.exists():
        sys.exit(f"Guarda el cliente OAuth de escritorio en {CLIENTE}.")
    try:
        vincular()
    except SinCuenta as e:
        sys.exit(str(e))
    except (requests.RequestException, KeyError, ValueError):
        sys.exit("Google no pudo completar la autorización de lectura.")
