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
