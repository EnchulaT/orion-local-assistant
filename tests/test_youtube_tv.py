"""La búsqueda no reproduce. La acción aceptada conserva destino, ID y permisos."""
from types import SimpleNamespace

import pytest
import requests

import tools
from core.permisos import Permisos
from tools import multimedia
from tools.mis_tools import control_tv


@pytest.mark.parametrize("orden, nombre", [
    ("Busca salsa en el YouTube del televisor y ponla", "youtube_tv"),
    ("busca en youtube del televisor salsa y reprodúcelo", "youtube_tv"),
    ("pon en la tele salsa de youtube", "youtube_tv"),
    ("Pon salsa en el YouTube del televisor", "youtube_tv"),
    ("Oriel, reproduce en YouTube de la tele salsa", "youtube_tv"),
    ("pon en el televisor salsa en YouTube", "youtube_tv"),
    ("pon en YouTube salsa en la tele", "youtube_tv"),
    ("Busca salsa en YouTube en el televisor", "buscar_youtube_tv"),
    ("busca en el YouTube del televisor salsa", "buscar_youtube_tv"),
    ("busca en la tele salsa en YouTube", "buscar_youtube_tv"),
    ("busca en YouTube de la TV salsa", "buscar_youtube_tv"),
])
def test_destino_explicito(orden, nombre):
    assert len(tools.partir_ordenes(orden)) == 1
    assert tools.match_shortcut(orden) == (nombre, {"consulta": "salsa"})


def test_no_cambiar_destino_ni_reproducir_por_modelo():
    validar = tools.registry.validar_propuesta
    catalogo = tools.get_tools()
    pedido = "busca salsa en el YouTube del televisor"
    for nombre in ("reproducir_youtube", "open_youtube", "youtube_tv"):
        assert validar(nombre, {"consulta": "salsa"}, pedido, catalogo) is None
    assert validar("youtube_tv", {"consulta": "salsa"}, "pon salsa en YouTube", catalogo) is None
    assert tools.match_shortcut("no pongas salsa en YouTube en la tele") is None
    assert tools.match_shortcut("busca salsa en YouTube")[0] == "open_youtube"


@pytest.mark.parametrize("respuesta, acepta", [
    ("sí", True), ("sí, sí, sí, por favor", True), ("no", False),
    ("sí, sí, mejor no", False), ("sí y apaga la tele", False),
])
def test_buscar_solo_propone_el_primer_video(monkeypatch, respuesta, acepta):
    monkeypatch.setattr(multimedia, "_resultado_video", lambda _: ("aBcD1234xyz", "Mi canción"))
    preguntas, acciones = [], []
    agente = SimpleNamespace(
        preguntar=lambda callback, **kwargs: preguntas.append(callback),
        execute_action_and_get_result=lambda *args: acciones.append(args) or "SAY::Listo.")
    texto = multimedia.buscar_youtube_tv("salsa", context=agente)
    assert "Mi canción" in texto and not acciones
    preguntas[0](respuesta)
    assert acciones == ([("youtube_tv", {"consulta": "salsa", "video_id": "aBcD1234xyz"})] if acepta else [])


def test_aceptacion_truncada_pregunta_una_vez_sin_reproducir(monkeypatch):
    monkeypatch.setattr(multimedia, "_resultado_video", lambda _: ("aBcD1234xyz", "Mi canción"))
    preguntas = []
    agente = SimpleNamespace(preguntar=lambda callback, **kwargs: preguntas.append(callback))
    multimedia.buscar_youtube_tv("salsa", context=agente)
    assert "¿Pongo" in preguntas[0]("Sí, sí, sí, por lo")
    assert preguntas[1]("Sí, por") is False
    assert len(preguntas) == 2


def test_reproduccion_mantiene_autorizacion():
    permiso = Permisos({}, pantalla=lambda *args: False)
    assert permiso.decidir("buscar_youtube_tv", {}) == "consulta"
    assert permiso.decidir("youtube_tv", {}) == "denegado"
    sin_red = Permisos({"internet": False})
    for accion in ("buscar_youtube_tv", "youtube_tv"):
        assert sin_red.decidir(accion, {}) == "sin internet"


def test_enviar_id_aceptado_sin_repetir_busqueda(monkeypatch):
    post = []
    monkeypatch.setattr(control_tv, "_ip", lambda: "192.0.2.1")
    monkeypatch.setattr(control_tv, "_encendida", lambda: True)
    abierta = [True]
    monkeypatch.setattr(control_tv, "_esperar_corriendo", lambda *a: abierta[0])
    monkeypatch.setattr(multimedia, "primer_video", lambda _: pytest.fail("no repetir la búsqueda"))
    monkeypatch.setattr(requests, "post", lambda url, **kw: post.append((url, kw)) or SimpleNamespace(status_code=201))
    assert "No pude" in multimedia.youtube_tv("salsa", video_id="https://example.com")
    assert not post
    assert "Envié" in multimedia.youtube_tv("salsa", video_id="aBcD1234xyz")
    assert post[0][0].endswith("/ws/apps/YouTube")
    assert post[0][1]["data"] == "v=aBcD1234xyz"
    assert not post[0][1]["allow_redirects"]
    assert "YouTube está abierto" in multimedia.youtube_tv("salsa", video_id="aBcD1234xyz")
    abierta[0] = False
    resultado = multimedia.youtube_tv("salsa", video_id="aBcD1234xyz")
    assert "no veo YouTube abierto" in resultado and "está abierto" not in resultado
