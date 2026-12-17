"""R11 (G09–G18): el centro de avisos armado como en el arranque (`centro_avisos.crear`) con lecturas simuladas.
Distingue la consulta manual (siempre disponible) de la supervisión activa (opt-in)."""
import datetime as dt
import types

from core import centro_avisos as ca


class Agenda:
    def __init__(self): self.lista = []
    def activos(self): return list(self.lista)


class Mundo:
    """El agente en miniatura: lo dicho, la voz que puede o no hablar, y lecturas del sistema que se mueven."""
    def __init__(self, **cfg):
        self.dichos, self.voz = [], True
        self.mem, self.red, self.bat = (100, 50), True, {"hay": True, "pct": 80, "cargando": False}
        self.ahora = dt.datetime(2026, 12, 17, 10, 0)
        self.agenda = Agenda()
        self.centro = ca.crear({"monitores_activos": True, "monitor_ram_pct": 90, **cfg}, self.agenda,
                               self._decir, lambda: self.voz)
        por = {m.origen: m for m in self.centro.monitores}
        por["ram"]._leer = lambda: {"MemTotal": self.mem[0], "MemAvailable": self.mem[1], "SwapTotal": 0, "SwapFree": 0}
        por["ram"]._procesos = lambda *a: [("firefox", 1, 2**30, 0)]
        por["red"]._leer = lambda: {"conectada": self.red}
        por["bateria"]._leer = lambda: self.bat
        por["descargas"]._listar = lambda carpeta: []
        por["agenda"]._ahora = lambda: self.ahora
        for o in ("disco", "cpu"):                     # lecturas reales de estos dos: no deben decir nada aquí
            por[o].muestrear = lambda: []
        self.por = por

    def _decir(self, aviso):
        self.dichos.append(aviso)
        getattr(aviso, "al_sonar", lambda ok: None)(True)       # la voz confirma que sonó

    def rondas(self, n):
        for _ in range(n):
            self.centro.revisar()


def test_apagado_por_defecto_y_la_consulta_manual_no_depende_del_centro():
    assert ca.crear({}, Agenda(), print) is None
    from tools import estado_pc
    r = estado_pc.handle_estado_pc({"texto": "cuánta memoria tengo libre"}, types.SimpleNamespace())
    assert "SAY::" in str(r) or r                       # responde sin supervisión activa


def test_ram_umbral_sostenido_un_solo_aviso_y_recuperacion():
    m = Mundo()
    m.mem = (100, 5)                                    # 95 % en uso
    m.rondas(2); assert not m.dichos                    # aún no se sostiene
    m.rondas(1); assert len(m.dichos) == 1
    m.rondas(10); assert len(m.dichos) == 1             # sin repetir
    m.mem = (100, 50)
    m.rondas(3)
    assert len(m.dichos) == 2 and "normaliz" in str(m.dichos[1])
    m.rondas(5); assert len(m.dichos) == 2
    m.mem = (100, 5); m.rondas(3)
    assert len(m.dichos) == 3                           # se rearma


def test_red_una_caida_corta_no_avisa_y_una_larga_si_una_vez():
    m = Mundo()
    m.red = False; m.rondas(2); m.red = True; m.rondas(3)
    assert not m.dichos
    m.red = False; m.rondas(3); m.rondas(5)
    assert len(m.dichos) == 1 and "conexi" in str(m.dichos[0])
    m.red = True; m.rondas(3)
    assert len(m.dichos) == 2


def test_bateria_aviso_critico_y_rearme_al_cargar():
    m = Mundo()
    m.bat = {"hay": True, "pct": 19, "cargando": False}; m.rondas(3)
    assert len(m.dichos) == 1
    m.bat = {"hay": True, "pct": 9, "cargando": False}; m.rondas(3)
    assert len(m.dichos) == 2 and "9%" in str(m.dichos[1])
    m.bat = {"hay": True, "pct": 9, "cargando": True}; m.rondas(2)
    assert len(m.dichos) == 3                           # «conectaste el cargador»
    m.bat = {"hay": True, "pct": 19, "cargando": False}; m.rondas(2)
    assert len(m.dichos) == 4                           # se rearmó
    m.rondas(5); assert len(m.dichos) == 4


def test_sin_bateria_o_lectura_invalida_no_hay_incidentes():
    m = Mundo()
    m.bat = {"hay": False, "pct": None, "cargando": False}; m.rondas(4)
    m.bat = {"hay": True, "pct": None, "cargando": False}; m.rondas(4)
    assert not m.dichos


def test_voz_no_disponible_retiene_y_dice_una_sola_vez_al_volver():
    m = Mundo()
    m.voz = False
    m.mem = (100, 5); m.bat = {"hay": True, "pct": 8, "cargando": False}
    m.rondas(6)
    assert not m.dichos
    m.voz = True; m.rondas(1)
    assert len(m.dichos) == 1                           # agrupado
    m.rondas(10); assert len(m.dichos) == 1


def test_recuperado_antes_de_decirse_no_se_anuncia():
    m = Mundo()
    m.voz = False
    m.mem = (100, 5); m.rondas(3)
    m.mem = (100, 50); m.rondas(3)
    m.voz = True; m.rondas(2)
    assert not m.dichos                                 # pasó solo mientras no se podía hablar


def test_sin_recibo_de_voz_se_reintenta_y_se_agota_sin_repetir_para_siempre():
    m = Mundo()
    m._decir = lambda aviso: aviso.al_sonar(False)
    m.centro.avisar = m._decir
    m.mem = (100, 5)
    m.rondas(30)
    assert "ram" in m.centro.agotados and not m.centro.activos


def test_agenda_proxima_una_vez_y_sin_modelo():
    m = Mundo()
    m.agenda.lista = [{"id": "x1", "texto": "llamar a Juan", "cuando": "2026-12-17T10:10", "avisado": False, "hecho": False}]
    m.rondas(4)
    assert len(m.dichos) == 1 and "10 minutos" in str(m.dichos[0])


def test_la_agenda_ya_entregada_por_el_vigilante_no_se_repite_aqui():
    m = Mundo()
    m.agenda.lista = [{"id": "x1", "texto": "llamar a Juan", "cuando": "2026-12-17T10:10", "avisado": False, "hecho": False,
                       "entregas": {"voz": {"ocurrencia": "2026-12-17T10:10", "estado": "entregado"}}}]
    m.rondas(4)
    assert not m.dichos


def test_un_aviso_pendiente_que_escala_se_dice_como_critico():
    m = Mundo()
    m.voz = False
    m.bat = {"hay": True, "pct": 19, "cargando": False}; m.rondas(1)
    m.bat = {"hay": True, "pct": 9, "cargando": False}; m.rondas(1)
    m.voz = True; m.rondas(1)
    assert len(m.dichos) == 1 and "9%" in str(m.dichos[0])
