"""R04: la cola de trabajos y el centro de avisos entregan con recibo de la voz (D12): un resultado solo queda
«entregado» cuando el aviso sonó COMPLETO, y nunca se pierde por una caída, un corte o un fallo."""
import threading
import time

import pytest

from core.avisos_entrega import Aviso, recibo
from core.centro_avisos import CentroAvisos
from core.monitores import Incidente
from core.trabajos import ColaTrabajos
from tests.test_cola_tts import Ctx, Stream, cola_con, esperar


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def hacer(tmp_path, procesar=None, **kw):
    dichos, reloj = [], Reloj()
    kw.setdefault("reloj_pared", reloj)
    c = ColaTrabajos(tmp_path / "c.db", procesar or (lambda t, x, d: f"R-{x}"), dichos.append, **kw)
    c.dichos, c.reloj_p = dichos, reloj
    return c


def estado_entrega(c, i):
    with c._db() as db:
        return db.execute("SELECT estado, entregado, entrega_intentos FROM trabajos WHERE id=?", (i,)).fetchone()[:]


def test_r04_el_aviso_va_en_un_Aviso_y_solo_queda_entregado_cuando_suena_completo(tmp_path):
    c = hacer(tmp_path)
    i = c.agregar("encargo", "uno")
    c.paso()                                                  # paso() ya intenta entregar
    assert len(c.dichos) == 1 and isinstance(c.dichos[0], Aviso)
    assert estado_entrega(c, i) == ("hecho", 2, 1)            # enviando: aún no se sabe
    assert c.entregar() == 0                                  # no se repite mientras suena
    c.dichos[0].al_sonar(True)
    assert estado_entrega(c, i) == ("hecho", 1, 1) and c.entregar() == 0 and len(c.dichos) == 1


def test_r04_resultado_y_entrega_pendiente_se_guardan_juntos(tmp_path):
    """Una caída justo después de guardar el resultado no deja un «hecho» que nadie va a decir."""
    c = hacer(tmp_path)
    c.entregar = lambda: None                                 # «cae» antes de poder entregar
    i = c.agregar("encargo", "uno")
    c.paso()
    assert estado_entrega(c, i) == ("hecho", 0, 0)
    c2 = hacer(tmp_path)
    assert c2.entregar() == 1 and "R-uno" in c2.dichos[0]


def test_r04_fallo_o_corte_conserva_el_resultado_y_reintenta_con_espera(tmp_path):
    c = hacer(tmp_path, entrega_espera_s=60)
    i = c.agregar("encargo", "uno")
    c.paso()
    c.dichos[0].al_sonar(False)                               # la voz no pudo decirlo
    assert estado_entrega(c, i) == ("hecho", 0, 1) and c.entregar() == 0      # espera antes de repetir
    c.reloj_p.t += 61
    assert c.entregar() == 1 and len(c.dichos) == 2
    c.dichos[1].al_sonar("cortado")                           # la usuaria lo calló a mitad: no cuenta como oído
    assert estado_entrega(c, i)[1] == 0 and c.consultar(i)["resultado"] == "R-uno"
    c.reloj_p.t += 61
    assert c.entregar() == 1
    c.dichos[2].al_sonar(True)
    assert estado_entrega(c, i) == ("hecho", 1, 3)


def test_r04_reintentos_limitados_quedan_agotados_y_visibles(tmp_path):
    c = hacer(tmp_path, entrega_max=2, entrega_espera_s=1)
    i = c.agregar("encargo", "uno")
    c.paso()
    for n in range(2):
        c.dichos[n].al_sonar(False)
        c.reloj_p.t += 5
        c.entregar()
    assert estado_entrega(c, i) == ("hecho", 4, 2)
    assert len(c.dichos) == 2 and c.entregar() == 0           # no hay un tercer intento
    assert c.consultar(i)["resultado"] == "R-uno" and c.entrega_pendiente()[0]["entregado"] == 4


def test_r04_recibo_tardio_de_un_intento_viejo_no_cambia_nada(tmp_path):
    c = hacer(tmp_path, entrega_espera_s=1)
    i = c.agregar("encargo", "uno")
    c.paso()
    c.dichos[0].al_sonar(False)
    c.reloj_p.t += 5
    c.entregar()                                              # intento 2 en vuelo
    c.dichos[0].al_sonar(True)                                # recibo atrasado del intento 1
    assert estado_entrega(c, i) == ("hecho", 2, 2)
    c.dichos[1].al_sonar(True)
    assert estado_entrega(c, i) == ("hecho", 1, 2)
    c.dichos[1].al_sonar(False)                               # y uno doble después de entregar
    assert estado_entrega(c, i)[1] == 1


def test_r04_caida_mientras_enviaba_deja_entrega_incierta_y_lo_avisa(tmp_path):
    a = hacer(tmp_path)
    i = a.agregar("encargo", "uno")
    a.paso()                                                  # «enviando» y el agente cae sin recibo
    b = hacer(tmp_path)
    assert b.recuperar() == {} and estado_entrega(b, i)[1] == 3
    assert b.entregar() == 1 and b.dichos[0].startswith("No sé si alcanzaste a oír esto.") and "R-uno" in b.dichos[0]
    b.dichos[0].al_sonar(True)
    c = hacer(tmp_path)
    c.recuperar()
    assert estado_entrega(c, i) == ("hecho", 1, 2) and c.entregar() == 0


def test_r04_reinicio_en_cada_transicion_no_pierde_ni_repite(tmp_path):
    # 1) tras «hecho/pendiente de decir»
    a = hacer(tmp_path)
    i = a.agregar("encargo", "uno")
    a.entregar = lambda: None
    a.paso()
    b = hacer(tmp_path); b.recuperar()
    assert b.entregar() == 1
    # 2) tras «enviando»: incierta, y se repite una vez
    c = hacer(tmp_path); c.recuperar()
    assert estado_entrega(c, i)[1] == 3 and c.entregar() == 1
    c.dichos[0].al_sonar(True)
    # 3) tras «entregado»: nada que repetir
    d = hacer(tmp_path); d.recuperar()
    assert estado_entrega(d, i)[1] == 1 and d.entregar() == 0 and d.dichos == []


def test_r04_enviando_sin_recibo_por_mucho_tiempo_pasa_a_incierta(tmp_path):
    c = hacer(tmp_path, enviando_max_s=100)
    i = c.agregar("encargo", "uno")
    c.paso()
    c.reloj_p.t += 50
    assert c.entregar() == 0
    c.reloj_p.t += 60
    assert c.entregar() == 1 and c.dichos[1].startswith("No sé si")


def test_r04_varios_resultados_en_un_aviso_comparten_recibo_y_video_no_los_pierde(tmp_path):
    libre = [False]
    c = hacer(tmp_path, disponible=lambda: libre[0])
    a, b = c.agregar("encargo", "a"), c.agregar("encargo", "b")
    c.paso(); c.paso()
    assert c.dichos == [] and [estado_entrega(c, x)[1] for x in (a, b)] == [0, 0]      # vídeo: se retienen
    libre[0] = True
    assert c.entregar() == 2 and len(c.dichos) == 1 and "Terminé 2 encargos." in c.dichos[0]
    c.dichos[0].al_sonar(True)
    assert [estado_entrega(c, x)[1] for x in (a, b)] == [1, 1]


def test_r04_resultado_vacio_o_incompleto_no_se_anuncia_como_exito(tmp_path):
    c = hacer(tmp_path, lambda t, x, d: None if x == "nada" else "   ")
    a, b = c.agregar("encargo", "nada"), c.agregar("encargo", "blanco")
    c.paso(); c.paso()
    assert [c.consultar(x)["estado"] for x in (a, b)] == ["falló", "falló"]
    assert all("Ya terminé" not in str(d) for d in c.dichos) and c.dichos
    assert not c.verificar(a) and not c.comprobante(a)["completo"]


def test_r04_si_avisar_lanza_el_resultado_se_conserva(tmp_path):
    def rota(msg):
        raise RuntimeError("sin voz")
    c = ColaTrabajos(tmp_path / "c.db", lambda *a: "ok", rota, entrega_espera_s=0)
    i = c.agregar("encargo", "x")
    c.paso()
    assert estado_entrega(c, i) == ("hecho", 0, 1)


# ---- la cola de voz real manda «cortado» solo a quien lo entiende ----

def test_r04_recibo_traduce_cortado_para_los_receptores_antiguos():
    visto = []
    recibo(visto.append, "cortado")
    nuevo = visto.append
    def r(ok): visto.append(("nuevo", ok))
    r.distingue_cortes = True
    recibo(r, "cortado")
    assert visto == [True, ("nuevo", "cortado")]


def test_r04_cola_tts_distingue_completo_de_cortado():
    ctx, streams, resultado = Ctx(), [], []
    cola = cola_con(ctx, streams, [])

    def al_sonar(ok):
        resultado.append(ok)
    al_sonar.distingue_cortes = True
    with ctx.tts_queue_lock:
        ctx.tts_queue.append(Aviso("hola", al_sonar))
    assert esperar(lambda: resultado) and resultado == [True]
    ctx.interrupted.set()
    with ctx.tts_queue_lock:
        ctx.tts_queue.append(Aviso("otro", al_sonar))
    assert esperar(lambda: len(resultado) == 2)
    cola.detener()
    assert resultado == [True, "cortado"]


# ---- centro de avisos ----

def inc(clave="ram", nivel="aviso", msg="La RAM está alta."):
    return Incidente("ram", clave, nivel, msg, "", {})


class MonFalso:
    origen = "ram"

    def __init__(self):
        self.cola = []

    def muestrear(self):
        r, self.cola = self.cola, []
        return r


def centro(**kw):
    dichos, mon, reloj = [], MonFalso(), Reloj()
    c = CentroAvisos([mon], dichos.append, con_recibo=True, reloj=reloj, **kw)
    return c, mon, dichos, reloj


def test_r04_incidente_solo_queda_activo_cuando_suena(tmp_path):
    c, mon, dichos, _ = centro()
    mon.cola = [inc()]
    c.revisar()
    assert isinstance(dichos[0], Aviso) and c.estado()["enviando"] == ["ram"] and c.activos == {}
    mon.cola = [inc()]; c.revisar()
    assert len(dichos) == 1                                  # no se repite mientras suena
    dichos[0].al_sonar(True)
    assert list(c.activos) == ["ram"]
    mon.cola = [inc("ram", "recuperado", "Ya bajó.")]; c.revisar()
    assert "Ya bajó" in str(dichos[1])


def test_r04_si_no_sono_el_incidente_se_reintenta_y_luego_se_agota(tmp_path):
    c, mon, dichos, _ = centro(reintentos=2)
    mon.cola = [inc()]
    c.revisar()
    dichos[0].al_sonar(False)
    assert c.estado()["pendientes"] == ["ram"] and c.activos == {}
    c.revisar()
    assert len(dichos) == 2
    dichos[1].al_sonar(False)
    assert c.estado()["agotados"] == ["ram"] and c.estado()["pendientes"] == []
    mon.cola = [inc()]; c.revisar()
    assert len(dichos) == 2                                  # agotado: no insiste


def test_r04_recibo_tardio_y_recuperacion_antes_de_sonar(tmp_path):
    c, mon, dichos, reloj = centro(enviando_max_s=10)
    mon.cola = [inc()]; c.revisar()
    reloj.t += 11
    c.entregar()                                             # vence el envío sin recibo → vuelve a pendiente y se reenvía
    assert len(dichos) == 2
    dichos[0].al_sonar(True)                                 # recibo del envío viejo: ignorado
    assert c.activos == {}
    mon.cola = [inc("ram", "recuperado", "Ya bajó.")]; c.revisar()   # se recupera mientras suena el 2.º
    dichos[1].al_sonar(True)
    assert c.activos == {} and len(dichos) == 2              # nunca estuvo «anunciado»: no hay «ya pasó»


def test_r04_el_agente_crea_el_centro_con_recibos():
    from core.centro_avisos import crear
    from types import SimpleNamespace
    c = crear({"monitores_activos": True}, SimpleNamespace(activos=lambda: []), lambda t: None)
    assert c.con_recibo is True
