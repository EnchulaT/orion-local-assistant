"""Cliente mínimo de la Web API de Spotify: PKCE, dispositivos y transferencia. Transporte inyectable para probar."""
import base64
import hashlib
import json
import os
import secrets
import urllib.parse
import urllib.request
from pathlib import Path

AUTORIZAR = "https://accounts.spotify.com/authorize"
TOKEN = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "user-read-playback-state user-modify-playback-state"
CARPETA = Path(os.environ.get("ORION_SPOTIFY_DIR", Path.home() / ".config" / "orion-spotify"))


class ErrorSpotify(Exception):
    pass


def transporte_urllib(metodo, url, cabeceras, cuerpo):
    """Devuelve (estado, dict). Los errores HTTP no lanzan: se devuelven para que el panel los muestre."""
    peticion = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(peticion, timeout=15) as r:
            datos = r.read()
            return r.status, (json.loads(datos) if datos else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def par_pkce():
    verificador = secrets.token_urlsafe(64)[:100]
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    return verificador, desafio


class Almacen:
    """Token en un archivo 0600 fuera del repositorio. Nunca se imprime ni se registra."""

    def __init__(self, ruta=None):
        self.ruta = Path(ruta) if ruta else CARPETA / "token.json"

    def leer(self):
        try:
            return json.loads(self.ruta.read_text())
        except (OSError, ValueError):
            return {}

    def guardar(self, datos):
        self.ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.ruta.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(datos, f)
        os.replace(tmp, self.ruta)

    def borrar(self):
        self.ruta.unlink(missing_ok=True)


class Cliente:
    def __init__(self, client_id, redirect_uri, almacen=None, transporte=transporte_urllib, ahora=None):
        import time
        self.client_id, self.redirect_uri = client_id, redirect_uri
        self.almacen = almacen or Almacen()
        self.transporte = transporte
        self.ahora = ahora or time.time
        self._pendiente = {}                                   # state -> verificador

    def url_autorizacion(self):
        verificador, desafio = par_pkce()
        estado = secrets.token_urlsafe(16)
        self._pendiente[estado] = verificador
        return AUTORIZAR + "?" + urllib.parse.urlencode({
            "client_id": self.client_id, "response_type": "code", "redirect_uri": self.redirect_uri,
            "state": estado, "scope": SCOPES, "code_challenge_method": "S256", "code_challenge": desafio})

    def _pedir_token(self, campos):
        cuerpo = urllib.parse.urlencode({**campos, "client_id": self.client_id}).encode()
        est, datos = self.transporte("POST", TOKEN, {"Content-Type": "application/x-www-form-urlencoded"}, cuerpo)
        if est != 200 or "access_token" not in datos:
            raise ErrorSpotify(f"Spotify rechazó la autorización ({est})")
        previo = self.almacen.leer()
        self.almacen.guardar({
            "access_token": datos["access_token"],
            "refresh_token": datos.get("refresh_token", previo.get("refresh_token", "")),
            "expira": self.ahora() + int(datos.get("expires_in", 3600)) - 60})

    def completar(self, estado, codigo):
        verificador = self._pendiente.pop(estado, None)
        if not verificador or not codigo:
            raise ErrorSpotify("Respuesta de autorización no reconocida (state distinto)")
        self._pedir_token({"grant_type": "authorization_code", "code": codigo,
                           "redirect_uri": self.redirect_uri, "code_verifier": verificador})

    def conectado(self):
        return bool(self.almacen.leer().get("refresh_token") or self.almacen.leer().get("access_token"))

    def _token(self):
        t = self.almacen.leer()
        if not t:
            raise ErrorSpotify("No hay sesión: pulsa Conectar")
        if self.ahora() >= t.get("expira", 0):
            if not t.get("refresh_token"):
                raise ErrorSpotify("La sesión caducó: pulsa Conectar")
            self._pedir_token({"grant_type": "refresh_token", "refresh_token": t["refresh_token"]})
            t = self.almacen.leer()
        return t["access_token"]

    def _llamar(self, metodo, ruta, cuerpo=None):
        cab = {"Authorization": f"Bearer {self._token()}"}
        datos = None
        if cuerpo is not None:
            cab["Content-Type"] = "application/json"
            datos = json.dumps(cuerpo).encode()
        est, resp = self.transporte(metodo, API + ruta, cab, datos)
        if est == 401:
            self.almacen.borrar()
            raise ErrorSpotify("Spotify cerró la sesión: pulsa Conectar")
        if est == 403:
            raise ErrorSpotify("Spotify pide cuenta Premium para esto")
        if est >= 400:
            raise ErrorSpotify(f"Spotify respondió {est}")
        return resp

    def dispositivos(self):
        return [{"id": d["id"], "nombre": d["name"], "tipo": d.get("type", ""), "activo": bool(d.get("is_active"))}
                for d in self._llamar("GET", "/me/player/devices").get("devices", []) if d.get("id")]

    def transferir(self, device_id, reproducir=True):
        self._llamar("PUT", "/me/player", {"device_ids": [device_id], "play": bool(reproducir)})

    def desconectar(self):
        self.almacen.borrar()
