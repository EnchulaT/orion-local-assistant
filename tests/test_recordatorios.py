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
    assert rec.handle_completar({"texto": "borra el recordatorio del médico"}, _Ctx()) \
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


# --- 2026-12-11: con sus palabras, resumen al arrancar, «¿y eso para cuándo?» ---

def test_sin_cuando_pregunta_para_cuando(almacen):
    preguntas = []

    class Ctx:
        config = {"recordatorios_preguntar_cuando": True}
        preguntar = staticmethod(preguntas.append)
    assert rec.handle_crear({"texto": "recuérdame comprar leche"}, Ctx(), ahora=AHORA) == "SAY::¿Y eso para cuándo?"
    assert almacen.activos() == []                                    # no se guarda todavía
    assert preguntas[0]("mañana a las 3") == "Listo, te recuerdo mañana a las 3 de la tarde: comprar leche."
    rec.handle_crear({"texto": "recuérdame llamar a Juan"}, Ctx(), ahora=AHORA)
    assert preguntas[1]("no sé, cuando sea") == "Anotado en tus pendientes: llamar a Juan."
    rec.handle_crear({"texto": "recuérdame lavar el carro"}, Ctx(), ahora=AHORA)
    assert preguntas[2]("olvídalo") == "Listo, no anoto nada."
    # «agrega … a mis pendientes» ya dice que no tiene fecha: no pregunta
    assert rec.handle_crear({"texto": "agrega comprar pilas a mis pendientes"}, Ctx(), ahora=AHORA) \
        == "SAY::Anotado en tus pendientes: comprar pilas."
    assert len(preguntas) == 3


def test_listar_con_sus_palabras_y_frase_nueva(almacen):
    almacen.agregar(interpretar("recuérdame hoy a las 5 llamar a Juan", AHORA), AHORA)

    class Ctx:
        config = {"recordatorios_con_sus_palabras": True}
    assert rec.handle_listar({"texto": "qué tengo hoy"}, Ctx(), ahora=AHORA) == \
        "REFORMULAR::Hoy tienes: llamar a Juan, a las 5 de la tarde."
    assert rec.handle_listar({"texto": "qué tengo hoy"}, None, ahora=AHORA).startswith("SAY::")
    import tools
    hit = tools.match_shortcut("¿qué recordatorios tengo mañana?", {"generic_tools_enabled": True})
    assert hit and hit[0] == "listar_recordatorios"


def test_resultado_reformular():
    from tools.resultados import interpretar as interpretar_resultado
    assert interpretar_resultado("REFORMULAR::Hoy tienes: x.") == ("reformular", "Hoy tienes: x.")


def test_resumen_al_arrancar_aunque_ya_se_haya_dicho_hoy(almacen):
    almacen.agregar(interpretar("agrega comprar pilas a mis pendientes", AHORA), AHORA)
    almacen.marcar_resumen(AHORA.date())
    dichos = []
    v = rec.Vigilante(almacen, dichos.append, _Presencia(), reloj=lambda: AHORA, al_arrancar=True)
    v.revisar()
    v.revisar()
    assert dichos == ["Buenos días. De pendientes: comprar pilas."]


def test_reformulador():
    from core.recordatorios import con_sus_palabras

    class Apagado:
        config = {}
    assert rec.reformulador(Apagado())("Oye, te recuerdo: x.") == "Oye, te recuerdo: x."
    literal = "Oye, te recuerdo: tienes cita con el médico a las 3 de la tarde."
    assert con_sus_palabras(literal, lambda p: "¡Ey! Tu cita con el médico es a las 3 de la tarde.") \
        == "¡Ey! Tu cita con el médico es a las 3 de la tarde."
    assert con_sus_palabras(literal, lambda p: "¡Ey! Tienes cita con el médico.") is None    # perdió la hora
    assert con_sus_palabras(literal, lambda p: "") is None


# --- Quitar varios (por número y por nombre) ------------------------------------------------------
def _tres(almacen):
    for frase in ["recuérdame que mañana a las 3 tengo cita con el médico",
                  "recuérdame pagar la luz el lunes", "anota comprar leche"]:
        almacen.agregar(interpretar(frase, AHORA), AHORA)


class _Ctx:
    def confirmar_en_pantalla(self, nombre, args):
        return nombre == "quitar_recordatorios" and bool(args["notas"])

    def __init__(self):
        self.preguntas = []

    def preguntar(self, responder, ventana_s=None):
        self.preguntas.append(responder)


def _activos(almacen):
    return sorted(r.texto for r in almacen.activos())


@pytest.mark.parametrize("respuesta, esperado", [
    ("el uno y el tres", [1, 3]), ("2, 4", [2, 4]), ("el primero", [1]), ("dos y dos", [2]), ("nada", []),
])
def test_numeros_dichos(respuesta, esperado):
    assert rec.numeros_dichos(respuesta) == esperado


def test_quitar_por_numero_con_confirmacion(almacen):
    _tres(almacen)
    ctx = _Ctx()
    dicho = rec.handle_quitar({"texto": "Podrías quitar los recordatorios, por favor"}, ctx)
    assert dicho.startswith("SAY::Tienes: 1, ") and "¿Cuáles quito?" in dicho
    assert ctx.preguntas[-1]("el uno y el tres").startswith("¿Quito ")
    assert _activos(almacen) == ["comprar leche", "pagar la luz", "tengo cita con el médico"]   # aún no
    assert ctx.preguntas[-1]("sí").startswith("Listo, quité ")
    assert len(almacen.activos()) == 1


def test_quitar_por_numero_y_decir_que_no(almacen):
    _tres(almacen)
    ctx = _Ctx()
    rec.handle_quitar({"texto": "quita los recordatorios"}, ctx)
    ctx.preguntas[-1]("todos")
    assert ctx.preguntas[-1]("no") == "Listo, no quito nada."
    assert len(almacen.activos()) == 3


def test_quitar_por_nombre_varios(almacen):
    _tres(almacen)
    dicho = rec.handle_quitar({"texto": "quita los recordatorios del médico y de la luz por favor"}, _Ctx())
    assert dicho == "SAY::Listo, quité tienes cita con el médico y pagar la luz."
    assert _activos(almacen) == ["comprar leche"]


def test_quitar_por_nombre_que_no_existe_pregunta_con_la_lista(almacen):
    _tres(almacen)
    ctx = _Ctx()
    dicho = rec.handle_quitar({"texto": "borra el recordatorio del dentista"}, ctx)
    assert dicho.startswith("SAY::No encontré ese. Tienes: 1, ")
    assert len(ctx.preguntas) == 1


def test_quitar_el_numero_dicho_de_una(almacen):
    _tres(almacen)
    ctx = _Ctx()
    assert rec.handle_quitar({"texto": "quita el recordatorio 2"}, ctx).startswith("SAY::¿Quito ")


def test_quitar_sin_recordatorios(almacen):
    assert rec.handle_quitar({"texto": "quita los recordatorios"}, _Ctx()) == "SAY::No tienes recordatorios."


# --- D01 (2026-12-15): altas incorrectas de la última sesión, anonimizadas -----------------------
# Evidencia: logs/bmo-20261215-124501.log, router → crear_recordatorio en las líneas 257, 1397 y 2585.
# Se anonimiza la marca del servicio de música; las otras dos frases no contienen datos personales.
FRASES_ERRONEAS_ULTIMA_SESION = [
    "Voy a hacer algo, voy a conseguir la prueba gratuita de tres meses de un servicio de música",
    "creado por quién",
    "Orión, por favor, ciérrate",
]


@pytest.mark.parametrize("texto", FRASES_ERRONEAS_ULTIMA_SESION)
def test_d01_reproduce_alta_incorrecta_de_la_ultima_sesion(almacen, texto):
    """D01 caracterizó el fallo; desde D02 la ruta del router y el handler deben rechazarlo."""
    from tools import registry
    propuesta = registry.validar_propuesta("crear_recordatorio", {"texto": texto}, texto, registry.get_tools())
    assert propuesta is None
    assert rec.handle_crear({"texto": texto}, ahora=AHORA) == "SAY::No anoté nada."
    assert almacen.activos() == []


def test_d02_cita_no_activa_ni_escribe(almacen):
    import tools
    from tools import registry
    for texto in ['Me dijo: «recuérdame mañana pagar el arriendo»',
                  'Me dijo: "recuérdame mañana pagar el arriendo"',
                  'Me dijo que recuérdame mañana pagar el arriendo']:
        assert tools.match_shortcut(texto, {"generic_tools_enabled": True}) is None
        assert registry.validar_propuesta("crear_recordatorio", {"texto": texto}, texto,
                                          registry.get_tools()) is None
        assert rec.handle_crear({"texto": texto}, ahora=AHORA) == "SAY::No anoté nada."
    assert almacen.activos() == []


def test_d02_negacion_explicita_no_escribe(almacen):
    import tools
    for texto in ["No quiero que me recuerdes comprar leche",
                  "No me pongas un recordatorio para mañana"]:
        assert not rec.pide_recordatorio(texto)
        assert tools.match_shortcut(texto, {"generic_tools_enabled": True}) is None
        assert rec.handle_crear({"texto": texto}, ahora=AHORA) == "SAY::No anoté nada."
    assert almacen.activos() == []


def test_d02_peticion_valida_crea_una_sola_vez(almacen):
    import tools
    from tools import registry
    texto = "Recuérdame mañana a las 9 comprar leche"
    assert tools.match_shortcut(texto, {"generic_tools_enabled": True})[0] == "crear_recordatorio"
    assert registry.validar_propuesta("crear_recordatorio", {"texto": texto}, texto,
                                      registry.get_tools()) == ("crear_recordatorio", {"texto": texto})
    assert rec.handle_crear({"texto": texto}, ahora=AHORA).startswith("SAY::Listo")
    assert [r.texto for r in almacen.activos()] == ["comprar leche"]


def test_d02_peticion_con_me_recuerdes(almacen):
    texto = "Necesito que me recuerdes mañana a las 9 comprar leche"
    assert rec.pide_recordatorio(texto)
    assert rec.handle_crear({"texto": texto}, ahora=AHORA).startswith("SAY::Listo")
    assert [r.texto for r in almacen.activos()] == ["comprar leche"]


def test_d03_aviso_no_completa_y_requiere_completarse(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("recuérdame sacar la ropa en 20 minutos", AHORA), AHORA)
    almacen.agregar(interpretar("recuérdame llamar a Juan en 20 minutos", AHORA), AHORA)
    v, dichos = _vigilante(almacen, reloj)
    reloj[0] = AHORA + dt.timedelta(minutes=21)
    v.revisar()
    assert len(dichos) == 1 and "sacar la ropa" in dichos[0] and "llamar a Juan" in dichos[0]   # D13: agrupados
    activos = Almacen(almacen.ruta).activos()
    assert len(activos) == 2
    assert all(r.avisado and not r.hecho for r in activos)
    v.revisar()
    assert len(dichos) == 1                                   # el aviso no se repite
    assert rec.handle_completar({"texto": "borra el recordatorio de la ropa"}, _Ctx()).startswith("SAY::Listo")
    assert [r.texto for r in Almacen(almacen.ruta).activos()] == ["llamar a Juan"]


def test_d03_disparador_al_volver_no_repite_sin_completar(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("recuérdame cuando vuelva que revise el correo", AHORA), AHORA)
    v, dichos = _vigilante(almacen, reloj)
    v.presencia.esta = False
    v.revisar()
    v.presencia.esta = True
    v.revisar()
    assert len(dichos) == 1
    assert almacen.activos()[0].avisado and not almacen.activos()[0].hecho
    v.presencia.esta = False
    v.revisar()
    v.presencia.esta = True
    v.revisar()
    assert len(dichos) == 1
    assert len(almacen.activos()) == 1


def test_d03_usuario_hablo_avisa_una_vez_y_conserva_pendiente(almacen):
    almacen.agregar(interpretar("recuérdame la próxima vez que hable contigo preguntar algo", AHORA), AHORA)
    v, dichos = _vigilante(almacen, [AHORA])
    v.usuario_hablo()
    v.usuario_hablo()
    assert len(dichos) == 1
    assert len(almacen.activos()) == 1
    assert almacen.activos()[0].avisado and not almacen.activos()[0].hecho


def test_d04_pendientes_y_vencidos_visibles_tras_cambiar_de_dia(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("recuérdame revisar el correo en 20 minutos", AHORA), AHORA)
    almacen.agregar(interpretar("agrega comprar pilas a mis pendientes", AHORA), AHORA)
    v, dichos = _vigilante(almacen, reloj)
    reloj[0] = AHORA + dt.timedelta(minutes=21)
    v.revisar()
    assert len(dichos) == 1
    vencido = next(r for r in almacen.activos() if r.texto == "revisar el correo")
    assert vencido.avisado and not vencido.hecho
    assert "revisar el correo" in v.resumen(reloj[0])               # el aviso no lo borra del resumen
    siguiente = AHORA + dt.timedelta(days=1)
    assert sorted(r.texto for r in Almacen(almacen.ruta).activos()) == \
        ["comprar pilas", "revisar el correo"]
    general = rec.handle_listar({"texto": "¿qué tengo pendiente?"}, ahora=siguiente)
    assert "revisar el correo" in general and "comprar pilas" in general
    hoy = rec.handle_listar({"texto": "¿qué tengo hoy?"}, ahora=siguiente)
    assert "Tienes atrasado: revisar el correo" in hoy
    assert "Y de pendientes: comprar pilas" in hoy
    assert rec.handle_completar({"texto": "borra el recordatorio del correo"}, _Ctx()).startswith("SAY::Listo")
    assert [r.texto for r in Almacen(almacen.ruta).activos()] == ["comprar pilas"]
    assert "revisar el correo" not in rec.handle_listar({"texto": "¿qué tengo pendiente?"}, ahora=siguiente)


def test_d04_aviso_vencido_sigue_siendo_removible(almacen):
    reloj = [AHORA]
    almacen.agregar(interpretar("recuérdame revisar el correo en 20 minutos", AHORA), AHORA)
    v, dichos = _vigilante(almacen, reloj)
    reloj[0] = AHORA + dt.timedelta(minutes=21)
    v.revisar()
    assert len(dichos) == 1
    assert rec.handle_quitar({"texto": "quita el recordatorio del correo"}, _Ctx()).startswith("SAY::Listo")
    assert almacen.activos() == []


@pytest.mark.parametrize("texto, periodo", [
    ("¿Y mañana?", "manana"), ("para mañana", "manana"), ("¿Y hoy?", "hoy"),
    ("¿Y esta semana?", "semana"), ("¿Y la próxima semana?", "semana"),
    ("¿Y pendientes?", "todo"), ("¿Y lo pendiente?", "todo"),
    ("¿Y el clima en Cali?", None), ("¿Y mañana qué tengo?", None),
])
def test_d06_periodo_de_seguimiento(texto, periodo):
    assert rec.periodo_de_seguimiento(texto) == periodo


def test_d06_consulta_guarda_tema_y_periodo(almacen):
    class Ctx:
        pass
    ctx = Ctx()
    rec.handle_listar({"texto": "¿qué tengo hoy?"}, ctx, ahora=AHORA)
    assert ctx.contexto_agenda == {"tema": "agenda", "periodo": "hoy"}
    rec.handle_listar({"texto": "¿qué tengo esta semana?"}, ctx, ahora=AHORA)
    assert ctx.contexto_agenda == {"tema": "agenda", "periodo": "semana"}
    assert rec.consulta_de_periodo("manana") == "¿qué tengo mañana?"
    assert rec.es_reconocimiento("Seguro") and not rec.es_reconocimiento("¿Y mañana?")


@pytest.mark.parametrize("texto, alterado", [
    ("Hoy tienes: pagar el arriendo a las 3 de la tarde y no comprar leche.",
     "Hoy tienes: pagar el arriendo a las 3 de la tarde y comprar leche."),
    ("Y de pendientes: comprar leche.", "Y de pendientes: comprar leche mañana."),
    ("Hoy tienes: pagar el arriendo el 15 de diciembre a las 3 de la tarde.",
     "Hoy tienes: pagar el arriendo el 16 de diciembre a las 3 de la tarde."),
    ("Y de pendientes: comprar leche.", "Y de pendientes: comprar 2 leches."),
    ("Y de pendientes: comprar leche.", "Y de pendientes: no comprar leche."),
])
def test_d07_reformulador_rechaza_datos_alterados(texto, alterado):
    from core.recordatorios import con_sus_palabras
    assert con_sus_palabras(texto, lambda p: alterado) is None


def test_d07_conserva_datos_cuando_el_reformulador_los_respeta():
    from core.recordatorios import con_sus_palabras
    texto = "Hoy tienes: pagar el arriendo a las 3 de la tarde y no comprar leche."
    crudo = "Hoy a las 3 de la tarde tienes que pagar el arriendo, y no compres leche."
    assert con_sus_palabras(texto, lambda p: crudo) == crudo


def test_d07_reformulador_usa_el_original_si_se_alteran(monkeypatch):
    original = "Hoy tienes: pagar el arriendo a las 3 de la tarde y no comprar leche."
    alterado = "Hoy tienes: pagar el arriendo a las 3 de la tarde y comprar leche."

    class Ctx:
        config = {"recordatorios_con_sus_palabras": True}
    monkeypatch.setattr(rec, "_llamar_llm", lambda context, **k: (lambda p: alterado))
    assert rec.reformulador(Ctx())(original) == original
