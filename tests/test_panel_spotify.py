"""H14: panel manual de Spotify con transporte simulado. Sin red ni credenciales reales."""
import ast
import json
import stat
import threading
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from panel_spotify import __main__ as panel
from panel_spotify.api import Almacen, Cliente, ErrorSpotify, par_pkce

RAIZ = Path(__file__).resolve().parents[1]


class Falso:
    def __init__(self, respuestas):
        self.respuestas, self.llamadas = list(respuestas), []

    def __call__(self, metodo, url, cab, cuerpo):
        self.llamadas.append((metodo, url, cab, cuerpo))
        return self.respuestas.pop(0)


def cliente(tmp_path, respuestas, ahora=1000):
    t = Falso(respuestas)
    return Cliente("CID", "http://127.0.0.1:8765/callback", Almacen(tmp_path / "t.json"), t, lambda: ahora), t


def conectar(c):
    url = c.url_autorizacion()
    estado = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    c.completar(estado, "COD")


def test_pkce_desafio_es_sha256_del_verificador():
    import base64, hashlib
    v, d = par_pkce()
    assert 43 <= len(v) <= 128
    assert d == base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


def test_url_de_autorizacion_pide_solo_los_permisos_de_reproduccion(tmp_path):
    c, _ = cliente(tmp_path, [])
    q = urllib.parse.parse_qs(urllib.parse.urlparse(c.url_autorizacion()).query)
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == ["CID"]
    assert set(q["scope"][0].split()) == {"user-read-playback-state", "user-modify-playback-state"}


def test_state_desconocido_se_rechaza(tmp_path):
    c, t = cliente(tmp_path, [])
    with pytest.raises(ErrorSpotify):
        c.completar("falso", "COD")
    assert t.llamadas == []


def test_token_se_guarda_con_permisos_0600_y_sin_secreto_de_cliente(tmp_path):
    c, t = cliente(tmp_path, [(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})])
    conectar(c)
    assert stat.S_IMODE((tmp_path / "t.json").stat().st_mode) == 0o600
    cuerpo = t.llamadas[0][3].decode()
    assert "code_verifier=" in cuerpo and "client_secret" not in cuerpo and "Authorization" not in t.llamadas[0][2]


def test_dispositivos_y_transferencia(tmp_path):
    c, t = cliente(tmp_path, [
        (200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600}),
        (200, {"devices": [{"id": "d1", "name": "Samsung TV", "type": "TV", "is_active": False}, {"name": "sin id"}]}),
        (204, {})])
    conectar(c)
    assert c.dispositivos() == [{"id": "d1", "nombre": "Samsung TV", "tipo": "TV", "activo": False}]
    c.transferir("d1")
    metodo, url, cab, cuerpo = t.llamadas[-1]
    assert (metodo, url) == ("PUT", "https://api.spotify.com/v1/me/player")
    assert json.loads(cuerpo) == {"device_ids": ["d1"], "play": True} and cab["Authorization"] == "Bearer AT"


def test_renueva_el_token_caducado(tmp_path):
    c, t = cliente(tmp_path, [(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 100}),
                              (200, {"access_token": "AT2", "expires_in": 3600}), (200, {"devices": []})], ahora=1000)
    conectar(c)
    c.ahora = lambda: 5000
    c.dispositivos()
    assert b"grant_type=refresh_token" in t.llamadas[1][3]
    assert Almacen(tmp_path / "t.json").leer()["refresh_token"] == "RT"       # se conserva
    assert t.llamadas[2][2]["Authorization"] == "Bearer AT2"


@pytest.mark.parametrize("estado,texto", [(401, "cerró la sesión"), (403, "Premium"), (500, "500")])
def test_errores_de_spotify_dan_mensaje_claro(tmp_path, estado, texto):
    c, _ = cliente(tmp_path, [(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600}), (estado, {})])
    conectar(c)
    with pytest.raises(ErrorSpotify, match=texto):
        c.dispositivos()
    if estado == 401:
        assert not c.conectado()


def test_sin_sesion_pide_conectar(tmp_path):
    c, _ = cliente(tmp_path, [])
    with pytest.raises(ErrorSpotify, match="Conectar"):
        c.dispositivos()


def test_panel_http_lista_y_transfiere(tmp_path):
    c, t = cliente(tmp_path, [(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600}),
                              (200, {"devices": [{"id": "d<1>", "name": "TV <b>", "type": "TV"}]}), (204, {}),
                              (200, {"devices": []})])
    conectar(c)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), panel.crear_manejador(c))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        pagina = urllib.request.urlopen(base + "/").read().decode()
        assert "TV &lt;b&gt;" in pagina and "TV <b>" not in pagina          # escapado
        urllib.request.urlopen(urllib.request.Request(base + "/transferir", data=b"id=d1", method="POST"))
        assert json.loads(t.llamadas[2][3])["device_ids"] == ["d1"]
    finally:
        srv.shutdown()


def test_el_panel_escucha_solo_en_loopback():
    assert '("127.0.0.1", PUERTO)' in (RAIZ / "panel_spotify" / "__main__.py").read_text()


def test_ningun_modulo_de_voz_ni_herramientas_importa_el_panel_y_el_panel_no_importa_el_agente():
    for ruta in RAIZ.rglob("*.py"):
        rel = ruta.relative_to(RAIZ).parts
        if rel[0] in ("venv", "piper", "models", "tests", "panel_spotify", "llama.cpp", "node_modules") or ".git" in rel:
            continue
        for nodo in ast.walk(ast.parse(ruta.read_text(errors="ignore"))):
            nombres = ([a.name for a in nodo.names] if isinstance(nodo, ast.Import)
                       else [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) else [])
            assert not any(n.split(".")[0] == "panel_spotify" for n in nombres), f"{ruta} importa el panel"
    for ruta in (RAIZ / "panel_spotify").glob("*.py"):
        for nodo in ast.walk(ast.parse(ruta.read_text())):
            nombres = ([a.name for a in nodo.names] if isinstance(nodo, ast.Import)
                       else [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) and not nodo.level else [])
            assert not any(n.split(".")[0] in {"core", "tools", "llm", "audio", "agent", "remoto"} for n in nombres)


def test_auditoria_el_panel_y_el_tablero_conviven_en_puertos_distintos(tmp_path):
    from core.config import DEFAULT_CONFIG
    from ui.tablero import Tablero
    assert panel.PUERTO != DEFAULT_CONFIG["tablero_puerto"]
    assert panel.REDIRECT == f"http://127.0.0.1:{panel.PUERTO}/callback"
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); libre = s.getsockname()[1]
    tablero = Tablero(libre, tmp_path / "t.db")           # simula el tablero principal en su propio puerto
    tablero.iniciar()
    c, _ = cliente(tmp_path, [])
    srv = ThreadingHTTPServer(("127.0.0.1", 0), panel.crear_manejador(c))   # el panel, otro puerto, a la vez
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert srv.server_address[1] != libre
        assert urllib.request.urlopen(f"http://127.0.0.1:{libre}/").status == 200
        assert "Spotify" in urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/").read().decode()
    finally:
        srv.shutdown(); tablero.detener()


def test_auditoria_el_panel_se_niega_a_usar_el_puerto_del_tablero(monkeypatch, capsys):
    monkeypatch.setattr(panel, "PUERTO", panel.PUERTO_TABLERO)
    assert panel.main() == 2 and "tablero" in capsys.readouterr().out
