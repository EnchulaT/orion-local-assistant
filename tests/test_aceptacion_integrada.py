"""R13: un día de uso recorrido por las entradas reales (voz simulada y celular) con agenda real en SQLite,
planes, encargos, reinicios, errores y denegaciones. Solo los dispositivos son dobles."""
import datetime as dt
import threading

import pytest

import tools
from core import fallos
from core.agenda_sqlite import AlmacenSQLite
from core.config import load_config
from core.silencio import ModoSilencio
from tests.test_agent import agent, bot  # noqa: F401
from tools.recordatorios import Vigilante

AHORA = dt.datetime.now().replace(second=0, microsecond=0)     # los tools usan el reloj real al crear


@pytest.fixture(scope="module", autouse=True)
def catalogo():
    tools.load_user_tools(load_config())


class ColaFalsa:
    """Lo único que el turno le pide a la cola de trabajos."""
    def __init__(self, lista): self.lista = lista
    def agregar(self, tipo, texto, **k): self.lista.append((tipo, texto))
    def hay_conversacion(self): return False
    def conversacion_activa(self): return False
    def fin_conversacion(self): pass
    def debe_ceder(self, *a, **k): return False


class Dia:
    """El portátil de un usuario: agente, agenda en disco, cola de trabajos, reloj, presencia y voz."""

    def __init__(self, agent, tmp_path, monkeypatch):
        from core.comprension import ContextoIntencion
        self.agent, self.reloj, self.presente, self.vistos, self.dichos = agent, AHORA, True, [], []
        self.ruta = str(tmp_path / "agenda.db")
        self.cola = []
        self.silencio = ModoSilencio(lambda: self.reloj)
        self.b = bot(agent, session_memory=[], dicho_en_turno=[], intencion=ContextoIntencion(), plan_pendiente=None,
                     thinking_sound_active=threading.Event(), permanent_memory=[{"role": "system"}], tools_supported=True,
                     _fallo=False, silencio=self.silencio,
                     trabajos=ColaFalsa(self.cola))
        self.b._cerrar_turno = lambda *a, **k: None
        self.b._turno_router = lambda texto: False
        self.b._turno_llm = lambda texto: self.b.dichos.append("[LLM] " + texto) or True
        self.b.permisos.verificar = lambda: True
        monkeypatch.setattr(tools.recordatorios, "_almacen", lambda ctx: self.almacen)
        monkeypatch.setitem(agent.CURRENT_CONFIG, "generic_tools_enabled", True)
        monkeypatch.setitem(agent.CURRENT_CONFIG, "internet", True)
        tools.recordatorios._estado["ultimos"] = []
        self.reiniciar()

    @property
    def almacen(self):
        return AlmacenSQLite(self.ruta)

    def reiniciar(self):
        """El agente se apaga y vuelve a arrancar: todo lo que iba en vuelo se olvida, lo guardado no."""
        from types import SimpleNamespace
        presencia = SimpleNamespace(actualizar=lambda: None, presente=lambda: self.presente, ventana=("", ""),
                                    marcar_actividad=lambda: None)
        self.vigilante = Vigilante(self.almacen, self.dichos.append, presencia, resumen_del_dia=False,
                                   reloj=lambda: self.reloj, mostrar=lambda t, c: self.vistos.append(t) or True,
                                   confirma=True, disponible=lambda: not self.silencio.activo())

    def decir(self, texto):
        self.b.dichos.clear()
        self.b.chat_and_respond(texto)
        return " ".join(map(str, self.b.dichos))

    def avanzar(self, **kw):
        self.reloj += dt.timedelta(**kw)


@pytest.fixture
def dia(agent, tmp_path, monkeypatch):  # noqa: F811
    return Dia(agent, tmp_path, monkeypatch)


def test_recordatorio_por_voz_sobrevive_a_un_reinicio_y_suena_una_sola_vez(dia):
    dia.decir("recuérdame llamar a Juan en 10 minutos")
    assert len(dia.almacen.activos()) == 1
    dia.reiniciar()
    dia.avanzar(minutes=11)
    dia.vigilante.revisar()
    assert len(dia.vistos) == 1 and len(dia.dichos) == 1                # pantalla y voz a la hora
    dia.reiniciar()                                                     # se apagó antes del recibo de la voz
    dia.avanzar(minutes=3)
    dia.vigilante.revisar()
    assert len(dia.dichos) == 2 and "No sé si alcanzaste" in str(dia.dichos[1])
    dia.dichos[1].al_sonar(True)
    dia.reiniciar()
    dia.avanzar(hours=1)
    dia.vigilante.revisar()
    assert len(dia.dichos) == 2                                         # ya no se repite
    assert not dia.almacen.activos()[0].hecho                           # avisar no completa la tarea


def test_silencio_pedido_por_voz_retiene_la_voz_hasta_que_termina(dia):
    assert "no te hablaré" in dia.decir("no me hables por una hora")
    dia.decir("recuérdame tomar agua en 10 minutos")
    dia.avanzar(minutes=15)
    dia.vigilante.revisar()
    assert len(dia.vistos) == 1 and not dia.dichos
    dia.avanzar(minutes=50)
    dia.vigilante.revisar()
    assert len(dia.dichos) == 1


def test_ausente_ve_la_notificacion_y_oye_el_resumen_al_volver(dia):
    dia.decir("recuérdame sacar la basura en 5 minutos")
    dia.presente = False
    dia.avanzar(minutes=30)
    dia.vigilante.revisar()
    assert len(dia.vistos) == 1 and not dia.dichos
    dia.presente = True
    dia.vigilante.revisar()
    assert len(dia.dichos) == 1


def test_el_celular_no_puede_apagar_ni_el_plan_saltarse_permisos(dia, monkeypatch):
    efectos = []
    monkeypatch.setattr(dia.agent.tools, "execute_tool", lambda n, args=None, context=None: efectos.append(n) or "SAY::ok")
    dia.b.permisos.verificar = lambda: False
    dia.b.permisos.pantalla = lambda *a: False
    dia.b.salida_remota = []
    dia.b.permisos.iniciar("REMOTO")
    dia.decir("apaga el computador")
    assert "system_shutdown" not in efectos
    dia.b.permisos.iniciar("sin identificar")
    out = dia.decir("abre Spotify y luego abre YouTube")
    assert efectos == [] and ("Cancelé" in out or "confirmación" in out), out


def test_encargo_por_voz_va_a_la_cola_una_vez(dia):
    dia.decir("encárgate de revisar el disco")
    assert dia.cola == [("encargo", "revisar el disco")]


def test_un_tool_que_falla_no_tumba_el_turno_y_queda_registrado(dia, monkeypatch):
    def roto(nombre, args=None, context=None):
        raise RuntimeError("falló /home/aln/algo")
    monkeypatch.setattr(dia.agent.tools, "execute_tool", roto)
    for _ in range(3):
        try:
            dia.decir("qué hora es")
        except Exception:
            pytest.fail("el turno no debe propagar el error del tool")
    assert dia.b._fallo
    props = fallos.propuestas(min_veces=3)
    assert props and "aln" not in str(props[0])
