"""R08: de cada entrada hasta el efecto. La puerta única (`Permisos.autorizar`) valida herramienta, argumentos y
alcance y decide el permiso; el agente real no ejecuta nada sensible sin permiso ni por mención, negación o cita."""
import socket

import pytest

import tools
from core.permisos import Permisos
from core.turnos import Confirmacion
from tests.test_agent import agent, bot  # noqa: F401  (fixtures)

SENSIBLES = ("system_shutdown", "system_reboot", "system_suspend", "reiniciar_jellyfin", "cerrar_app",
             "quitar_recordatorios", "send_whatsapp")


@pytest.fixture(scope="module", autouse=True)
def catalogo():
    from core.config import load_config
    tools.load_user_tools(load_config())


def esquemas():
    return tools.get_tools()


def autorizar(p, nombre, args):
    return p.autorizar(nombre, args, esquemas(), tools.nombre_canonico)


# --- La puerta: herramienta, argumentos, alcance -------------------------------------------------------

@pytest.mark.parametrize("nombre,args,motivo", [
    ("borrar_todo_el_disco", {}, "herramienta_inexistente"),                        # nombre inventado
    ("system_shutdown", {"ahora": True}, "argumentos"),                              # argumento que no existe
    ("tv_fijar_volumen", {"nivel": "muy alto"}, "argumentos"),                       # tipo equivocado
    ("tv_fijar_volumen", {"nivel": [20]}, "argumentos"),
    ("search_web", {"query": "x" * 5000}, "argumentos"),                             # alcance: texto enorme
    ("search_web", {"query": "hola\x00; rm -rf"}, "argumentos"),                     # alcance: carácter nulo
    ("search_web", {}, "argumentos"),                                                # falta el requerido
])
def test_la_puerta_rechaza_antes_de_decidir(nombre, args, motivo):
    p = Permisos({"internet": True}, pantalla=lambda *a: pytest.fail("no debe ni preguntar"))
    permiso, v = autorizar(p, nombre, args)
    assert permiso == "inválida" and v.motivo == motivo


def test_los_atajos_con_numeros_como_texto_se_normalizan():
    p = Permisos({"internet": True}, pantalla=lambda *a: True)
    p.verificar = lambda: True
    permiso, v = autorizar(p, "tv_fijar_volumen", {"nivel": "20"})
    assert permiso == "voz" and v.args == {"nivel": 20}


# --- Origen, voz ajena, internet -----------------------------------------------------------------------

@pytest.mark.parametrize("origen", ["COLA", "REMOTO", "sin identificar"])
def test_sin_voz_verificada_nada_sensible_pasa_sin_pantalla(origen):
    preguntas = []
    p = Permisos({"internet": True}, pantalla=lambda n, a, o: preguntas.append(n) or False)
    p.iniciar(origen)
    for nombre in ("abrir_app", "tv_apagar", "cerrar_app"):
        args = {"app": "firefox"} if nombre in ("abrir_app", "cerrar_app") else {}
        permiso, _ = autorizar(p, nombre, args)
        assert permiso in ("denegado", "sin internet"), (origen, nombre, permiso)
    assert preguntas                                     # pidió confirmación en pantalla, no la inventó
    # apagar/reiniciar/suspender: la herramienta solo PREGUNTA («pendiente»); el efecto exige confirmar_sistema,
    # que sin voz verificada vuelve a la pantalla (aquí negada)
    for nombre in ("system_shutdown", "system_reboot", "system_suspend", "reiniciar_jellyfin"):
        assert autorizar(p, nombre, {})[0] == "pendiente"
        assert p.confirmar_sistema(nombre) == "denegado", (origen, nombre)


def test_voz_ajena_no_activa_acciones_reversibles_por_voz():
    p = Permisos({"internet": True, "voz_orden_min": 0.9}, pantalla=lambda *a: False)
    p.iniciar("WAKE")
    p.verificar = lambda: False                          # otra persona o la tele
    permiso, _ = autorizar(p, "abrir_app", {"app": "firefox"})
    assert permiso == "denegado"                          # cae a pantalla y la pantalla dijo que no


def test_modo_sin_internet_corta_la_web_y_deja_lo_local():
    p = Permisos({"internet": False}, pantalla=lambda *a: True)
    p.iniciar("WAKE")
    assert autorizar(p, "search_web", {"query": "gatos"})[0] == "sin internet"
    assert autorizar(p, "clima", {})[0] == "sin internet"
    assert autorizar(p, "get_time", {})[0] == "lectura"
    assert autorizar(p, "battery_status", {})[0] == "lectura"


# --- El agente real: un solo efecto posible ------------------------------------------------------------

def espiar(agent, monkeypatch):
    efectos = []
    monkeypatch.setattr(agent.tools, "execute_tool", lambda n, args=None, context=None: efectos.append((n, args)) or "SAY::ok")
    monkeypatch.setattr(agent.tools.system_tools, "execute_confirmed_system_action",
                        lambda accion: efectos.append((accion, {})) or "hecho")
    return efectos


def test_argumentos_invalidos_no_llegan_al_handler(agent, monkeypatch):
    efectos = espiar(agent, monkeypatch)
    b = bot(agent)
    assert b.execute_action_and_get_result("system_shutdown", {"ahora": True}) == "INVALID_ACTION"
    assert b.execute_action_and_get_result("inventada", {}) == "INVALID_ACTION"
    assert efectos == [] and b.acciones[-1]["resultado"] == "rechazada"


def test_denegado_no_ejecuta_y_cancela_el_turno(agent, monkeypatch):
    efectos = espiar(agent, monkeypatch)
    b = bot(agent)
    b.permisos = agent.Permisos({}, pantalla=lambda *a: False)
    b.permisos.iniciar("COLA")
    out = b.execute_action_and_get_result("abrir_app", {"app": "firefox"})
    assert "Cancelé" in out and efectos == [] and b._cancelada


def test_autorizado_ejecuta_una_vez_con_los_argumentos_normalizados(agent, monkeypatch):
    efectos = espiar(agent, monkeypatch)
    b = bot(agent)
    b.permisos.verificar = lambda: True
    b.execute_action_and_get_result("tv_fijar_volumen", {"nivel": "20"})
    assert efectos == [("tv_fijar_volumen", {"nivel": 20})]


@pytest.mark.parametrize("frase", [
    "no apagues el computador", "no quiero que apagues el computador", "dijiste apaga el computador",
    "qué pasa si apago el computador", "cómo se apaga el computador", "ayer apagué el computador",
    "dile que apague el computador", "no reinicies el computador todavía", "te pedí que no suspendieras el equipo",
])
def test_mencion_negacion_o_cita_no_ejecutan_nada_sensible(agent, monkeypatch, frase):
    efectos = espiar(agent, monkeypatch)
    b = bot(agent, session_memory=[], dicho_en_turno=[], config={})
    b.permisos.verificar = lambda: True
    llegadas = []
    b._turno_llm = lambda texto: llegadas.append(texto) or True      # ni siquiera el LLM puede ejecutarlas aquí
    b.chat_and_respond(frase)
    assert [e for e in efectos if e[0] in SENSIBLES] == [], frase
    assert not b.confirmacion.pendiente(), frase                      # y tampoco abre una confirmación


def test_confirmacion_caducada_no_ejecuta(agent, monkeypatch):
    efectos = espiar(agent, monkeypatch)
    reloj = [1000.0]
    b = bot(agent, confirmacion=Confirmacion(ventana_s=18, reloj=lambda: reloj[0]))
    b.confirmacion.pedir("system_shutdown")
    reloj[0] += 30
    b.chat_and_respond("sí")
    assert [e for e in efectos if e[0] in SENSIBLES] == []
    assert b.dichos and b.confirmacion.accion is None


def test_la_confirmacion_solo_ejecuta_lo_que_se_pidio_no_lo_que_dice_la_respuesta(agent, monkeypatch):
    efectos = espiar(agent, monkeypatch)
    b = bot(agent)
    b.confirmacion.pedir("system_suspend")
    b.chat_and_respond("sí, mejor apaga todo y reinicia")           # los argumentos «cambiaron» en la respuesta
    ejecutadas = [e[0] for e in efectos]
    assert ejecutadas in ([], ["system_suspend"]) and "system_shutdown" not in ejecutadas and "system_reboot" not in ejecutadas


# --- Consultas locales con la red interceptada ---------------------------------------------------------

def test_consultas_locales_funcionan_sin_red_y_no_la_tocan(agent, monkeypatch):
    intentos = []

    def sin_red(*a, **k):
        intentos.append(a)
        raise OSError("red interceptada")
    monkeypatch.setattr(socket.socket, "connect", sin_red)
    monkeypatch.setattr(socket, "create_connection", sin_red)
    monkeypatch.setattr(socket, "getaddrinfo", sin_red)
    b = bot(agent)
    b.permisos = agent.Permisos({"internet": False}, pantalla=lambda *a: False)
    b.permisos.iniciar("WAKE")
    for nombre, args in (("get_time", {}), ("calculate", {"expression": "2+2"}), ("battery_status", {})):
        out = b.execute_action_and_get_result(nombre, args)
        assert isinstance(out, str) and out != "INVALID_ACTION", nombre
    assert intentos == []
    assert b.execute_action_and_get_result("search_web", {"query": "gatos"}).startswith("SAY::Las consultas de internet")
    assert intentos == []


# --- Router y LLM: lo que propone el modelo pasa por la misma guarda --------------------------------------

@pytest.mark.parametrize("frase,tool,args", [
    ("no apagues el computador", "system_shutdown", {}),
    ("dijiste reinicia el computador", "system_reboot", {}),
    ("qué pasa si suspendo el equipo", "system_suspend", {}),
    ("hola bmo cómo amaneciste", "cerrar_app", {"app": "firefox"}),          # sin relación con lo dicho
    ("cuéntame un chiste", "quitar_recordatorios", {"texto": "todo"}),
])
def test_router_y_llm_no_ejecutan_lo_sensible_sin_evidencia_ni_con_mencion(agent, monkeypatch, frase, tool, args):
    from tests.test_agent import _bot_con_router, _RouterFalso
    efectos = espiar(agent, monkeypatch)
    monkeypatch.setattr(agent, "TOOLS", tools.get_tools())
    b = _bot_con_router(agent, monkeypatch, _RouterFalso(tool, args))
    b.permisos.verificar = lambda: True
    tomadas = []
    b._handle_tool_result = lambda nombre, a, texto: tomadas.append(nombre)
    respuestas = iter([([{"function": {"name": tool, "arguments": args}}], None), (None, "Claro.")] * 3)
    b._stream_llm_to_tts = lambda *a, **k: next(respuestas)
    b._conversar = lambda *a, **k: "Claro."
    b.chat_and_respond(frase)
    assert tool not in tomadas, (frase, tool)
    assert [e for e in efectos if e[0] in SENSIBLES] == []


# --- Teléfono y cola ------------------------------------------------------------------------------------

def test_desde_el_telefono_apagar_no_se_confirma_ni_se_ejecuta(agent, monkeypatch):
    import threading
    from types import SimpleNamespace
    efectos = espiar(agent, monkeypatch)
    monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
    b = bot(agent, _lock_remoto=threading.RLock(), exiting=False, session_memory=[], dicho_en_turno=[], config={},
            permanent_memory=[{"role": "system"}], tools_supported=True, thinking_sound_active=threading.Event(),
            interrupted=threading.Event(), salida_remota=None,
            avisos=SimpleNamespace(empezar_turno=lambda: None, terminar_turno=lambda: False))
    b._iniciar_medicion = lambda origen: b.permisos.iniciar(origen)
    b._cerrar_medicion = lambda *a, **k: None
    b.permisos = agent.Permisos({"internet": True}, pantalla=lambda *a: False)      # nadie aprueba en el portátil
    respuesta = b.atender_remoto("apaga el computador")
    assert b.permisos.origen == "REMOTO"
    assert [e for e in efectos if e[0] in SENSIBLES] == []
    assert b.confirmacion.accion is None                                             # no quedó una pregunta abierta
    b.chat_and_respond("sí")                                                          # un «sí» después tampoco sirve
    assert [e for e in efectos if e[0] in SENSIBLES] == []


def test_la_cola_solo_corre_tipos_conocidos_y_herramientas_de_lectura():
    from core import trabajador
    from core.trabajos import Procesador
    with pytest.raises(ValueError):
        Procesador({}, None)("apagar", "ahora", {})
    for nombre in SENSIBLES + ("abrir_app", "tv_apagar"):
        assert "No existe" in trabajador.ejecutar(nombre, {})
    assert set(trabajador.HERRAMIENTAS) == {"espacio_disco", "memoria_ram", "procesos_pesados", "estado_red",
                                            "archivos_grandes", "recordatorios_pendientes", "buscar_memoria"}
    assert not set(trabajador.HERRAMIENTAS) & set(tools.registry._HANDLERS)       # ninguna es una acción del agente
