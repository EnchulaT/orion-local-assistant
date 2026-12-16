"""D12: entrega por ocurrencia y canal (pantalla y voz), con confirmación."""
import datetime as dt
from types import SimpleNamespace

from core.agenda_sqlite import AlmacenSQLite
from core.avisos_entrega import Aviso
from core.recordatorios import interpretar
from tests.test_cola_tts import Ctx, cola_con, esperar
from tools.recordatorios import REINTENTO_S, Vigilante

AHORA = dt.datetime(2026, 12, 16, 10, 0)


class Mundo:
    def __init__(self, tmp_path, pantalla_falla=False):
        self.almacen = AlmacenSQLite(str(tmp_path / "a.db"))
        self.ahora, self.presente, self.dichos, self.vistos = AHORA, True, [], []
        self.pantalla_falla = pantalla_falla

    def vigilante(self):
        """Uno nuevo = el agente reiniciado (lo que iba en vuelo se olvida)."""
        presencia = SimpleNamespace(actualizar=lambda: None, presente=lambda: self.presente, ventana=("", ""),
                                    marcar_actividad=lambda: None)

        def mostrar(texto, clave):
            self.vistos.append((texto, clave))
            return not self.pantalla_falla
        return Vigilante(self.almacen, self.dichos.append, presencia, resumen_del_dia=False,
                         reloj=lambda: self.ahora, mostrar=mostrar, confirma=True)

    def vencido(self, texto="llamar a Juan mañana a las 3"):
        r = self.almacen.agregar(interpretar(texto, self.ahora), self.ahora)
        self.ahora += dt.timedelta(days=2)
        return r

    def registro(self):
        return self.almacen.activos()[0]


def test_no_cuenta_como_avisado_hasta_que_suena_y_no_se_duplica_en_vuelo(tmp_path):
    m = Mundo(tmp_path)
    m.vencido()
    v = m.vigilante()
    v.revisar()
    v.revisar()
    assert len(m.dichos) == 1 and not m.registro().avisado
    m.dichos[0].al_sonar(True)
    r = m.registro()
    assert r.avisado and not r.hecho and r.entregas["voz"]["estado"] == "entregado"
    v.revisar()
    assert len(m.dichos) == len(m.vistos) == 1


def test_fallo_antes_de_confirmar_se_reintenta_pasado_un_rato(tmp_path):
    m = Mundo(tmp_path)
    m.vencido()
    v = m.vigilante()
    v.revisar()
    m.dichos[0].al_sonar(False)
    v.revisar()
    assert len(m.dichos) == 1
    m.ahora += dt.timedelta(seconds=REINTENTO_S + 1)
    v.revisar()
    assert len(m.dichos) == 2 and len(m.vistos) == 1      # la pantalla ya estaba entregada


def test_tras_un_reinicio_un_envio_incierto_se_repite_avisando_que_quiza_ya_lo_dijo(tmp_path):
    m = Mundo(tmp_path)
    m.vencido()
    m.vigilante().revisar()
    m.vigilante().revisar()
    assert len(m.dichos) == 2 and "No sé si alcanzaste" in m.dichos[1]
    m.dichos[1].al_sonar(True)
    m.vigilante().revisar()
    assert len(m.dichos) == 2


def test_fallo_despues_de_confirmar_no_repite(tmp_path):
    m = Mundo(tmp_path)
    m.vencido()
    m.vigilante().revisar()
    m.dichos[0].al_sonar(True)
    m.vigilante().revisar()
    assert len(m.dichos) == len(m.vistos) == 1


def test_ausente_se_ve_a_la_hora_y_se_oye_al_volver(tmp_path):
    m = Mundo(tmp_path)
    m.presente = False
    r = m.vencido()
    v = m.vigilante()
    v.revisar()
    v.revisar()
    assert m.dichos == [] and [c for _, c in m.vistos] == [r.id]
    m.presente = True
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 1


def test_pantalla_que_falla_se_reintenta_sin_repetir_la_voz(tmp_path):
    m = Mundo(tmp_path, pantalla_falla=True)
    m.vencido()
    v = m.vigilante()
    v.revisar()
    m.dichos[0].al_sonar(True)
    m.pantalla_falla = False
    v.revisar()
    v.revisar()
    assert len(m.dichos) == 1 and len(m.vistos) == 2


def test_reprogramar_es_una_ocurrencia_nueva_y_una_confirmacion_vieja_no_la_marca(tmp_path):
    m = Mundo(tmp_path)
    r = m.vencido()
    v = m.vigilante()
    v.revisar()
    m.almacen.marcar(r.id, cuando=(m.ahora + dt.timedelta(hours=1)).isoformat(timespec="minutes"), avisado=False)
    m.dichos[0].al_sonar(True)
    assert not m.registro().avisado
    m.ahora += dt.timedelta(hours=2)
    v.revisar()
    assert len(m.dichos) == 2 and len(m.vistos) == 2


def test_completado_mientras_sonaba_no_se_toca(tmp_path):
    m = Mundo(tmp_path)
    r = m.vencido()
    m.vigilante().revisar()
    m.almacen.marcar(r.id, hecho=True)
    m.dichos[0].al_sonar(True)
    (h,) = m.almacen.historicos()
    assert not h.avisado


def _sonar(aviso, ctx=None, falla=False):
    ctx, streams, resultado = ctx or Ctx(), [], []
    cola = cola_con(ctx, streams, [])
    if falla:
        cola._sintetizar = lambda texto: (_ for _ in ()).throw(RuntimeError("sin motor"))
    with ctx.tts_queue_lock:
        ctx.tts_queue.append(Aviso(aviso, resultado.append))
    assert esperar(lambda: resultado)
    cola.detener()
    return resultado


def test_la_cola_confirma_solo_lo_que_de_verdad_sono():
    assert _sonar("oye") == [True]
    assert _sonar("oye", falla=True) == [False]
