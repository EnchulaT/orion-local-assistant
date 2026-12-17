"""Página del celular (remoto/servidor.py) sin agente, micrófono ni red externa."""
import json
import ssl
import subprocess
import urllib.error
import urllib.request

import numpy as np
import pytest

from audio import fast_tts
from remoto import servidor as remoto
from remoto import tailscale


@pytest.mark.parametrize("ip", ["192.168.1.20", "10.0.0.5", "127.0.0.1", "::ffff:192.168.1.7", "8.8.8.8", "x"])
def test_lan_no_cuenta_como_par_tailscale(ip, monkeypatch):
    monkeypatch.setattr(tailscale, "_consulta", lambda *_: pytest.fail("se debe filtrar sin consultar"))
    assert not tailscale.es_par(ip, 123)


def test_misma_cuenta_y_lista_opcional(monkeypatch):
    ip = "100.64.1.2"
    monkeypatch.setattr(tailscale, "_consulta", lambda *_: {"Node": {"ID": 47}, "UserProfile": {"ID": 8}})
    assert tailscale.es_par(ip, 8) and tailscale.es_par(ip, 8, [ip])
    assert not tailscale.es_par(ip, 7) and not tailscale.es_par(ip, 8, ["100.64.1.3"])
    def falla(*args):
        raise subprocess.TimeoutExpired("tailscale", 3)
    monkeypatch.setattr(tailscale, "_consulta", falla)
    assert not tailscale.es_par(ip, 8)


def test_sin_tailscale_no_abre_en_lan(monkeypatch):
    monkeypatch.setattr(tailscale, "_consulta", lambda *_: {
        "BackendState": "Stopped", "Self": {"UserID": 8, "TailscaleIPs": ["100.64.1.2"]}})
    with pytest.raises(RuntimeError):
        tailscale.equipo()


def test_wav_sin_temporales(tmp_path, monkeypatch):
    from audio.stt_nemotron import leer_wav_mono
    monkeypatch.chdir(tmp_path)
    wav = remoto.wav_bytes(np.ones(24000, np.int16), 24000)
    muestras, sr = leer_wav_mono(remoto.a_wav16k(wav))
    assert len(muestras) == sr == 16000
    assert not list(tmp_path.iterdir())


def test_texto_ida_y_vuelta_por_https(tmp_path, monkeypatch):
    monkeypatch.setattr(remoto, "CARPETA_CERT", tmp_path)
    monkeypatch.setattr(tailscale, "equipo", lambda: ("127.0.0.1", 1, ""))
    monkeypatch.setattr(tailscale, "es_par", lambda ip, usuario, lista: ip == "127.0.0.1")
    s = remoto.Servidor(0, lambda texto: f"oí {texto}", lambda ruta: "",
                        lambda texto: (np.zeros(240, np.int16), 24000))
    s.puerto = 0
    s.iniciar()
    try:
        puerto = s.httpd.server_address[1]
        ctx = ssl.create_default_context(cafile=str(tmp_path / "cert-127.0.0.1.pem"))
        pedido = urllib.request.Request(f"https://127.0.0.1:{puerto}/texto", method="POST",
                                        data=json.dumps({"texto": "hola"}).encode(),
                                        headers={"Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(pedido, context=ctx, timeout=10).read())
        assert d["respuesta"] == "oí hola" and d["audio"]
        pagina = urllib.request.urlopen(f"https://127.0.0.1:{puerto}/", context=ctx, timeout=10).read()
        assert b"Mant\xc3\xa9n pulsado" in pagina
        for headers, cuerpo, esperado in [
                ({"Origin":"https://otra.example"}, b"{}", 403), ({"Host":"otra.example"}, b"{}", 403),
                ({"Content-Type":"text/plain"}, b"{}", 415), ({}, b"[]", 400), ({}, b"{", 400),
                ({}, b'{"texto":123}', 400), ({}, b" " * 17000, 400)]:
            req = urllib.request.Request(s.url + "/texto", data=cuerpo,
                                         headers={"Content-Type": "application/json", **headers})
            with pytest.raises(urllib.error.HTTPError) as fallo:
                urllib.request.urlopen(req, context=ctx, timeout=5)
            assert fallo.value.code == esperado
        pedido.add_header("X-Orion-Voz", "0")
        assert "audio" not in json.loads(urllib.request.urlopen(pedido, context=ctx, timeout=5).read())
        monkeypatch.setattr(tailscale, "es_par", lambda *_: False)
        with pytest.raises(urllib.error.HTTPError) as fallo:
            urllib.request.urlopen(pedido, context=ctx, timeout=5)
        assert fallo.value.code == 403
    finally:
        s.detener()


def test_turno_remoto_no_suena_en_el_parlante():
    class Ctx:
        salida_remota = []
    cola = fast_tts.nueva_cola(Ctx, {})
    assert cola._sintetizar("¿Qué tal?") is None
    assert Ctx.salida_remota == ["¿Qué tal?"]


# ---- J17: aplicación web instalable ----------------------------------------------------------------------------------
def _servidor(tmp_path, monkeypatch):
    monkeypatch.setattr(remoto, "CARPETA_CERT", tmp_path)
    monkeypatch.setattr(tailscale, "equipo", lambda: ("127.0.0.1", 1, ""))
    monkeypatch.setattr(tailscale, "es_par", lambda ip, usuario, lista: ip == "127.0.0.1")
    s = remoto.Servidor(0, lambda t: "ok", lambda w: "", lambda t: None)
    s.iniciar()
    ctx = ssl.create_default_context(cafile=str(tmp_path / "cert-127.0.0.1.pem"))
    return s, ctx


def test_j17_manifiesto_instalable_y_service_worker_acotado(tmp_path, monkeypatch):
    s, ctx = _servidor(tmp_path, monkeypatch)
    try:
        m = json.loads(urllib.request.urlopen(s.url + "/manifest.webmanifest", context=ctx, timeout=5).read())
        assert m["display"] == "standalone" and m["start_url"] == "/" and m["scope"] == "/" and m["icons"]
        r = urllib.request.urlopen(s.url + "/sw.js", context=ctx, timeout=5)
        sw = r.read().decode()
        assert r.headers["Content-Type"].startswith("text/javascript") and "__VERSION__" not in sw
        assert f'"{remoto.version_estaticos()}"' in sw
        # el service worker solo conoce archivos estáticos y no toca POST ni credenciales
        assert 'e.request.method !== "GET"' in sw and "/texto" not in sw and "/audio" not in sw
        for prohibido in ("localStorage", "Authorization", "token", "password", "cookie"):
            assert prohibido.lower() not in sw.lower(), prohibido
        assert "Cache-Control" not in sw
        assert r.headers["Cache-Control"] == "no-store"                    # el navegador siempre mira si hay versión nueva
    finally:
        s.detener()


def test_j17_el_acceso_privado_se_conserva_tambien_para_el_service_worker(tmp_path, monkeypatch):
    s, ctx = _servidor(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(tailscale, "es_par", lambda *_: False)
        for ruta in ("/sw.js", "/manifest.webmanifest", "/"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(s.url + ruta, context=ctx, timeout=5)
            assert e.value.code == 403
        req = urllib.request.Request(s.url + "/sw.js", headers={"Origin": "https://otra.example"})
        monkeypatch.setattr(tailscale, "es_par", lambda ip, u, l: True)
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, context=ctx, timeout=5)
        assert e.value.code == 403
    finally:
        s.detener()


def test_j17_la_version_cambia_cuando_cambia_un_archivo_y_la_pagina_lo_registra(tmp_path, monkeypatch):
    antes = remoto.version_estaticos()
    copia = tmp_path / "pagina"
    copia.mkdir()
    for n in remoto.ESTATICOS:
        (copia / n).write_bytes(remoto.PAGINA.with_name(n).read_bytes())
    monkeypatch.setattr(remoto, "PAGINA", copia / "index.html")
    assert remoto.version_estaticos() == antes
    (copia / "celular.css").write_text((copia / "celular.css").read_text() + "\n/* cambio */")
    assert remoto.version_estaticos() != antes
    js = remoto.RAIZ.joinpath("remoto/celular.js").read_text()
    assert 'serviceWorker.register("/sw.js")' in js and "controllerchange" in js


def test_j17_sin_contenido_personal_ni_credenciales_en_lo_que_se_cachea():
    import re
    sw = remoto.RAIZ.joinpath("remoto/sw.js").read_text()
    cascara = re.search(r"CASCARA = \[(.*?)\]", sw).group(1)
    rutas = re.findall(r'"([^"]+)"', cascara)
    assert rutas == ["/", "/celular.css", "/celular.js", "/orion.svg", "/manifest.webmanifest"]
    for nombre in remoto.ESTATICOS:
        texto = remoto.PAGINA.with_name(nombre).read_text(errors="ignore").lower()
        assert not re.search(r"\b(?:password|contrase|api[_-]?key|bearer)\b", texto)
        assert not re.search(r"(?:\d{1,3}\.){3}\d{1,3}", texto.replace("viewbox", ""))


# ---- J18: sincronización desde el celular ----------------------------------------------------------------------------
def test_sincronizar_por_https_sin_duplicar_el_efecto_al_reenviar(tmp_path, monkeypatch):
    from core import sincronizacion
    monkeypatch.setattr(remoto, "CARPETA_CERT", tmp_path)
    monkeypatch.setattr(tailscale, "equipo", lambda: ("127.0.0.1", 1, ""))
    monkeypatch.setattr(tailscale, "es_par", lambda ip, usuario, lista: ip == "127.0.0.1")
    efectos = []
    s = remoto.Servidor(0, lambda t: "ok", lambda w: "", lambda t: None)
    s.sincronizacion = sincronizacion.Servidor(str(tmp_path / "sync.db"), efectos.append)
    s.iniciar()
    try:
        ctx = ssl.create_default_context(cafile=str(tmp_path / "cert-127.0.0.1.pem"))

        def enviar(cuerpo, tipo="application/json", extra=None):
            req = urllib.request.Request(s.url + "/sincronizar", data=json.dumps(cuerpo).encode(),
                                         headers={"Content-Type": tipo, **(extra or {})})
            return json.loads(urllib.request.urlopen(req, context=ctx, timeout=5).read())
        op = {"op_id": "o1", "accion": "crear", "id": "p1", "tipo": "pendiente", "datos": {"texto": "comprar pan"}}
        a = enviar({"operaciones": [op], "desde": 0})
        b = enviar({"operaciones": [op], "desde": 0})               # la respuesta se perdió: reenvío
        assert a["resultados"][0]["estado"] == "ok" and b["resultados"][0].get("repetida")
        assert len(efectos) == 1 and a["cambios"][0]["id"] == "p1"
        conflicto = enviar({"operaciones": [{"op_id": "o2", "accion": "cambiar", "id": "p1", "base": 99,
                                             "datos": {"texto": "x"}}], "desde": 0})
        assert conflicto["resultados"][0]["estado"] == "conflicto"
        for cuerpo, headers, codigo in [({"operaciones": "no"}, {}, 400), ({"operaciones": [{"accion": "crear"}]}, {}, 400),
                                        ({"operaciones": [{"op_id": "x", "accion": "formatear"}]}, {}, 400),
                                        ({"operaciones": [op] * 51}, {}, 400), ({"operaciones": []}, {"Origin": "https://otra.example"}, 403)]:
            with pytest.raises(urllib.error.HTTPError) as fallo:
                enviar(cuerpo, extra=headers)
            assert fallo.value.code == codigo
        with pytest.raises(urllib.error.HTTPError) as fallo:
            enviar({"operaciones": []}, tipo="text/plain")
        assert fallo.value.code == 415
    finally:
        s.detener()


def test_sin_sincronizador_el_endpoint_no_existe(tmp_path, monkeypatch):
    s, ctx = _servidor(tmp_path, monkeypatch)
    try:
        req = urllib.request.Request(s.url + "/sincronizar", data=b'{"operaciones": []}',
                                     headers={"Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as fallo:
            urllib.request.urlopen(req, context=ctx, timeout=5)
        assert fallo.value.code == 404
    finally:
        s.detener()
