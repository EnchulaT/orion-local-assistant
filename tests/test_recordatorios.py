"""Recordatorios: entender fechas en español, guardar, tachar y avisar solo si estás presente."""
import datetime as dt

import pytest

from core.recordatorios import Almacen, a_segunda_persona, describir_cuando, interpretar, sintetizar_texto
import tools.recordatorios as rec

AHORA = dt.datetime(2026, 12, 4, 10, 30)          # viernes


@pytest.mark.parametrize("texto, cuando, que", [
    ("Recuérdame que mañana a las 3 tengo cita con el médico", dt.datetime(2026, 12, 5, 15, 0),
     "tengo cita con el médico"),
    ("recuérdame sacar la ropa de la lavadora en 20 minutos", dt.datetime(2026, 12, 4, 10, 50),
     "sacar la ropa de la lavadora"),
    ("BMO, recuérdame que el lunes tengo que entregar el informe", dt.datetime(2026, 12, 7, 9, 0),
     "tengo que entregar el informe"),
    ("recuérdame llamar a mi mamá esta noche", dt.datetime(2026, 12, 4, 20, 0), "llamar a mi mamá"),
    ("Recuérdame la entrega del proyecto el 15 de diciembre a las 7:30 de la noche",
     dt.datetime(2026, 12, 15, 19, 30), "la entrega del proyecto"),
    ("recuérdame en media hora apagar la estufa", dt.datetime(2026, 12, 4, 11, 0), "apagar la estufa"),
    ("recuérdame a las 9 de la mañana tomar la pastilla", dt.datetime(2026, 12, 5, 9, 0), "tomar la pastilla"),
    ("recuérdame que el próximo martes a las 2 y media tengo reunión", dt.datetime(2026, 12, 8, 14, 30),
     "tengo reunión"),
    ("recuérdame el viernes pagar el arriendo", dt.datetime(2026, 12, 11, 9, 0), "pagar el arriendo"),
    ("recuérdame a las 8 menos cuarto de la noche ver el partido", dt.datetime(2026, 12, 4, 19, 45),
     "ver el partido"),
])
def test_interpretar_cuando(texto, cuando, que):
    r = interpretar(texto, AHORA)
    assert (r.cuando, r.texto) == (cuando, que)


def test_disparadores_y_pendientes():
    r = interpretar("la próxima vez que abra Spotify recuérdame poner la playlist de estudio", AHORA)
    assert (r.app, r.texto, r.cuando) == ("spotify", "poner la playlist de estudio", None)
    r = interpretar("cuando abra visual studio code recuérdame hacer commit", AHORA)
    assert (r.app, r.texto) == ("visual studio code", "hacer commit")
    assert interpretar("recuérdame cuando vuelva que revise el correo", AHORA).al_volver
    assert interpretar("recuérdame la próxima vez que hable contigo preguntar por el clima", AHORA).al_hablar
    r = interpretar("agrega pagar el internet a mis pendientes", AHORA)
    assert (r.texto, r.cuando, r.app) == ("pagar el internet", None, None)


def test_hablarlo():
    assert a_segunda_persona("tengo que llamar a mi mamá") == "tienes que llamar a tu mamá"
    assert describir_cuando(dt.datetime(2026, 12, 4, 10, 50), AHORA) == "en 20 minutos"
    assert describir_cuando(dt.datetime(2026, 12, 5, 15, 0), AHORA) == "mañana a las 3 de la tarde"
    assert describir_cuando(dt.datetime(2026, 12, 8, 13, 0), AHORA) == "el martes a la una de la tarde"


@pytest.fixture
def almacen(tmp_path, monkeypatch):
    a = Almacen(str(tmp_path / "recordatorios.json"))
    monkeypatch.setitem(rec._estado, "almacen", a)
    return a


def test_crear_listar_tachar(almacen):
    assert rec.handle_crear({"texto": "Recuérdame que mañana a las 3 tengo cita con el médico"}, ahora=AHORA) \
        == "SAY::Listo, te recuerdo mañana a las 3 de la tarde: tienes cita con el médico."
    assert rec.handle_crear({"texto": "agrega pagar el internet a mis pendientes"}, ahora=AHORA) \
        == "SAY::Anotado en tus pendientes: pagar el internet."
    assert "cita con el médico, a las 3 de la tarde" in rec.handle_listar({"texto": "¿qué tengo mañana?"}, ahora=AHORA)
    assert "pagar el internet" in rec.handle_listar({"texto": "¿qué tengo hoy?"}, ahora=AHORA)
    assert rec.handle_completar({"texto": "borra el recordatorio del médico"}) \
        == "SAY::Listo, taché: tienes cita con el médico."
    assert [r.texto for r in almacen.activos()] == ["pagar el internet"]
    assert rec.handle_completar({"texto": "borra el recordatorio del dentista"}) == "SAY::No encontré ese recordatorio."
    # sobrevive a un reinicio
    assert [r.texto for r in Almacen(almacen.ruta).activos()] == ["pagar el internet"]


class _Presencia:
    def __init__(self):
        self.esta, self.ventana = True, ("", "")

    def actualizar(self):
        pass

    def presente(self):
        return self.esta

    def marcar_actividad(self):
        self.esta = True


def _vigilante(almacen, reloj):
    dichos = []
    v = rec.Vigilante(almacen, dichos.append, _Presencia(), resumen_del_dia=False, reloj=lambda: reloj[0])
    return v, dichos


def test_avisa_a_tiempo_y_espera_si_no_estas(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("recuérdame sacar la ropa en 20 minutos", AHORA), AHORA)
    v, dichos = _vigilante(almacen, reloj)
    v.revisar()
    assert dichos == []                                   # todavía no toca
    reloj[0] = AHORA + dt.timedelta(minutes=21)
    v.presencia.esta = False
    v.revisar()
    assert dichos == []                                   # toca, pero no estás
    reloj[0] = AHORA + dt.timedelta(hours=2)
    v.presencia.esta = True
    v.revisar()
    assert dichos == ["Oye, hace 2 horas te tocaba: sacar la ropa."]
    v.revisar()
    assert len(dichos) == 1                               # una sola vez


def test_app_volver_y_hablar(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("la próxima vez que abra Spotify recuérdame poner la playlist", AHORA), AHORA)
    almacen.agregar(interpretar("recuérdame cuando vuelva que revise el correo", AHORA), AHORA)
    almacen.agregar(interpretar("recuérdame la próxima vez que hable contigo preguntar algo", AHORA), AHORA)
    v, dichos = _vigilante(almacen, reloj)
    v.revisar()
    assert dichos == []
    v.presencia.ventana = ("Spotify", "Spotify Premium")
    v.revisar()
    assert dichos == ["Abriste spotify. Te recuerdo: poner la playlist."]
    v.presencia.esta = False
    v.revisar()
    v.presencia.esta = True
    v.revisar()
    assert dichos[-1] == "Ya volviste. Te recuerdo: revise el correo."
    v.usuario_hablo()
    assert dichos[-1] == "Me pediste que te recordara: preguntar algo."


def test_resumen_del_dia_una_vez(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("recuérdame hoy a las 5 llamar a Juan", AHORA), AHORA)
    almacen.agregar(interpretar("agrega comprar pilas a mis pendientes", AHORA), AHORA)
    dichos = []
    v = rec.Vigilante(almacen, dichos.append, _Presencia(), reloj=lambda: reloj[0])
    v.revisar()
    v.revisar()
    assert dichos == ["Buenos días. Hoy tienes: llamar a Juan, a las 5 de la tarde. Y de pendientes: comprar pilas."]


MADRUGADA = dt.datetime(2026, 12, 4, 0, 30)       # viernes 00:30: para quien habla aún es jueves


@pytest.mark.parametrize("texto, cuando, que", [
    ("Recuérdame que el viernes de dos a cuatro de la tarde tengo el parcial número cuatro de cálculo",
     dt.datetime(2026, 12, 4, 14, 0), "tengo el parcial número cuatro de cálculo"),
    ("Recuérdame también, por favor, que debo pagar el internet", None, "debo pagar el internet"),
    ("Recuérdame que De avanzar en el proyecto de vida universitaria, por favor", None,
     "avanzar en el proyecto de vida universitaria"),
    ("recuérdame mañana a las 3 llamar a Juan", dt.datetime(2026, 12, 4, 15, 0), "llamar a Juan"),
])
def test_madrugada_rangos_y_relleno(texto, cuando, que):
    r = interpretar(texto, MADRUGADA)
    assert (r.cuando, r.texto) == (cuando, que)


def test_sin_que_pregunta(almacen):
    preguntas = []

    class Ctx:
        preguntar = staticmethod(preguntas.append)
    salida = rec.handle_crear({"texto": "Por favor, recuérdame que el viernes de dos a cuatro de la tarde"},
                              Ctx(), ahora=AHORA)
    assert salida == "SAY::¿Qué te recuerdo el viernes 11 de diciembre a las 2 de la tarde?"
    assert preguntas[0]("tengo el parcial de cálculo") == \
        "Listo, te recuerdo el viernes 11 de diciembre a las 2 de la tarde: tienes el parcial de cálculo."
    rec.handle_crear({"texto": "recuérdame mañana"}, Ctx(), ahora=AHORA)
    assert preguntas[1]("nada") == "Listo, no anoto nada."


@pytest.mark.parametrize("dicho, que", [
    ("Agrega un recordatorio para el sábado a la una que tengo mi torneo de ajedrez en la sede de San Fernando",
     "tengo mi torneo de ajedrez en la sede de San Fernando"),
    ("Ponme un recordatorio para mañana a las 3 de llamar a mi mamá", "llamar a mi mamá"),
])
def test_pedido_con_recordatorio_para(dicho, que):
    assert interpretar(dicho, AHORA).texto == que


@pytest.mark.parametrize("texto, esperado", [
    ("tengo que ir a alistarme para ir a la iglesia", "tienes que ir a alistarte para ir a la iglesia"),
    ("sigue llamándome", "sigue llamándote"),
    ("firme el contrato", "firme el contrato"),
    ("mi hermano duerme", "tu hermano duerme"),
])
def test_segunda_persona_enclíticos(texto, esperado):
    assert a_segunda_persona(texto) == esperado


def test_sintetiza():
    r = sintetizar_texto("avanzar en el proyecto de vida universitaria, por favor",
                         lambda p: "avanzar en el proyecto de vida universitaria.")
    assert r == "avanzar en el proyecto de vida universitaria"


@pytest.mark.parametrize("respuesta", ["", "uno\ndos", "¡Claro! Aquí tienes la nota", "x" * 200,
                                       "comprar pan"])
def test_sintesis_rara_se_descarta(respuesta):
    assert sintetizar_texto("llamar a mi mamá por favor", lambda p: respuesta) is None


def test_fondo_actualiza_y_guarda_original(tmp_path):
    alm = Almacen(str(tmp_path / "r.json"))
    g = alm.agregar(interpretar("recuérdame avanzar en el proyecto de vida, por favor también", AHORA), AHORA)
    rec._sintetizar_en_fondo(g.id, g.texto, alm, lambda p: "avanzar en el proyecto de vida", en_hilo=False)
    r = alm.activos()[0]
    assert r.texto == "avanzar en el proyecto de vida" and r.original == g.texto


def test_fondo_con_ollama_caido_no_revienta(tmp_path, capsys):
    alm = Almacen(str(tmp_path / "r.json"))
    g = alm.agregar(interpretar("recuérdame pagar el internet", AHORA), AHORA)

    def caido(p):
        raise ConnectionError("sin ollama")
    rec._sintetizar_en_fondo(g.id, g.texto, alm, caido, en_hilo=False)
    assert alm.activos()[0].texto == g.texto
    assert "No pude sintetizar" in capsys.readouterr().out


def _cargar_script_limpiar():
    import importlib.util
    import pathlib
    ruta = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "limpiar_recordatorios.py"
    spec = importlib.util.spec_from_file_location("limpiar_recordatorios", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_limpiar(tmp_path):
    limpiar = _cargar_script_limpiar().limpiar
    alm = Almacen(str(tmp_path / "r.json"))
    alm._datos["recordatorios"] += [
        {"id": "a", "texto": "Por favor, recuérdame que de dos a cuatro de la tarde", "cuando": "2026-12-11T09:00",
         "app": None, "al_volver": False, "al_hablar": False, "avisado": False, "hecho": False},
        {"id": "b", "texto": "avanzar en el proyecto de vida universitaria, por favor", "cuando": None,
         "app": None, "al_volver": False, "al_hablar": False, "avisado": False, "hecho": False},
    ]
    cambios = limpiar(alm, lambda p: "avanzar en el proyecto de vida universitaria", AHORA)
    assert ("a", "Por favor, recuérdame que de dos a cuatro de la tarde", None) in cambios
    activos = {r.id: r for r in alm.activos()}
    assert "a" not in activos
    assert activos["b"].texto == "avanzar en el proyecto de vida universitaria"


def test_limpiar_sin_sintesis_deja_el_texto_original(tmp_path):
    limpiar = _cargar_script_limpiar().limpiar
    alm = Almacen(str(tmp_path / "r.json"))
    alm._datos["recordatorios"] += [
        {"id": "c", "texto": "recuérdame por favor llamar a mi mamá", "cuando": None, "app": None,
         "al_volver": False, "al_hablar": False, "avisado": False, "hecho": False},
    ]
    limpiar(alm, lambda p: "", AHORA)
    assert alm.activos()[0].texto == "recuérdame por favor llamar a mi mamá"


@pytest.mark.parametrize("texto, tool", [
    ("Agrega un recordatorio para el sábado a la una que tengo mi torneo de ajedrez", "crear_recordatorio"),
    ("créame un recordatorio para mañana de pagar el internet", "crear_recordatorio"),
    ("Necesito que pongas un recordatorio", "crear_recordatorio"),
    ("Qué cosas tengo para hacer el sábado", "listar_recordatorios"),
    ("qué tengo que hacer hoy", "listar_recordatorios"),
])
def test_frases_de_mis_logs(texto, tool):
    import tools
    m = tools.match_shortcut(texto, {"generic_tools_enabled": True})
    assert (m[0] if m else None) == tool


def test_pedido_sin_que_no_guarda_la_frase():
    assert interpretar("Necesito que pongas un recordatorio", AHORA).texto == ""
    r = interpretar("créame un recordatorio para mañana de pagar el internet", AHORA)
    assert "recordatorio" not in r.texto and "pagar el internet" in r.texto
