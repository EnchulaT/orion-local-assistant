"""D16: «ya lo hice» se vincula al último referente inequívoco."""
from types import SimpleNamespace

from tests.test_recuperacion import MundoD13
from tools import recordatorios as rec
from tools.registry import match_shortcut


def _ctx(m):
    rec._estado["almacen"] = m.almacen
    return SimpleNamespace(config={})


def _avisado(tmp_path, *textos):
    m = MundoD13(tmp_path)
    for t in textos:
        m.crear(t)
    m.suspender(5)
    m.vigilante().revisar()
    for d in m.dichos:               # R05: «eso» solo existe si el aviso llegó a sonar
        d.al_sonar(True)
    return m


def test_ya_lo_hice_completa_el_unico_referente(tmp_path):
    m = _avisado(tmp_path, "recuérdame llamar a Juan en 1 hora")
    out = rec.handle_completar_contexto({"texto": "ya lo hice"}, _ctx(m))
    assert out.startswith("SAY::Listo")
    assert m.almacen.activos() == [] and len(m.almacen.historicos()) == 1


def test_con_dos_candidatos_pide_aclarar_y_conserva_ambos(tmp_path):
    m = _avisado(tmp_path, "recuérdame llamar a Juan en 1 hora", "recuérdame pagar el agua en 1 hora")
    out = rec.handle_completar_contexto({"texto": "ya lo hice"}, _ctx(m))
    assert "cuál" in out.lower() and "Juan" in out and "agua" in out
    assert len(m.almacen.activos()) == 2 and all(not r.hecho for r in m.almacen.activos())


def test_aclarar_con_el_nombre_completa_solo_ese(tmp_path):
    m = _avisado(tmp_path, "recuérdame llamar a Juan en 1 hora", "recuérdame pagar el agua en 1 hora")
    out = rec.handle_completar_contexto({"texto": "ya hice lo de pagar el agua"}, _ctx(m))
    assert out.startswith("SAY::Listo")
    assert [r.texto for r in m.almacen.activos()] == ["llamar a Juan"]


def test_sin_referente_no_completa_nada(tmp_path):
    m = MundoD13(tmp_path)
    m.crear("recuérdame llamar a Juan en 1 hora")
    rec._estado["ultimos"] = []
    assert "No sé" in rec.handle_completar_contexto({"texto": "ya lo hice"}, _ctx(m))
    assert len(m.almacen.activos()) == 1


def test_el_aviso_solo_no_completa(tmp_path):
    m = _avisado(tmp_path, "recuérdame llamar a Juan en 1 hora")
    assert len(m.almacen.activos()) == 1 and not m.almacen.activos()[0].hecho


def test_atajos():
    for frase in ("ya lo hice", "ya terminé", "ya está listo"):
        assert match_shortcut(frase)[0] == "completar_contexto", frase
    assert match_shortcut("ya hice lo de la luz")[0] == "completar_recordatorio"
