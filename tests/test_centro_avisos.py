from core.centro_avisos import CentroAvisos
from core.monitores import Incidente


class Falso:
    def __init__(self, origen, rondas):
        self.origen, self._it = origen, iter(rondas)

    def muestrear(self):
        return next(self._it, [])


def inc(origen, nivel="aviso", clave=None, msg=None, prop=""):
    return Incidente(origen, clave or origen, nivel, msg or f"{origen} {nivel}.", prop)


def centro(monitores, **kw):
    dichos = []
    return CentroAvisos(monitores, dichos.append, **kw), dichos


def test_g18_un_incidente_se_anuncia_una_vez_y_se_rearma_al_recuperarse():
    c, d = centro([Falso("ram", [[inc("ram")], [inc("ram")], [inc("ram", "recuperado")], [inc("ram")]])])
    c.revisar(); c.revisar()
    assert d == ["ram aviso."]                                     # el segundo no repite
    c.revisar()
    assert len(d) == 2 and d[1] == "ram recuperado."               # dice que pasó
    c.revisar()
    assert len(d) == 3 and d[2] == "ram aviso."                    # rearmado: vuelve a avisar


def test_g18_prioriza_agrupa_y_limita_por_ronda_sin_perder_lo_demas():
    ms = [Falso("disco", [[inc("disco", "aviso")]]), Falso("ram", [[inc("ram", "critico", msg="RAM crítica.")]]),
          Falso("cpu", [[inc("cpu", "aviso")]]), Falso("red", [[inc("red", "aviso")]])]
    c, d = centro(ms, maximo=2)
    c.revisar()
    assert len(d) == 1 and d[0].startswith("Ojo, 2 cosas.") and d[0].index("RAM crítica.") < d[0].index("cpu aviso.")
    assert c.estado()["pendientes"] == ["disco", "red"]            # no se pierden
    c.revisar()
    assert "disco aviso." in d[1] and "red aviso." in d[1] and c.estado()["pendientes"] == []


def test_g18_misma_fuente_se_junta_y_la_propuesta_va_una_vez():
    c, d = centro([Falso("disco", [[inc("disco", clave="disco:/", msg="A.", prop="¿Reviso?"),
                                    inc("disco", clave="disco:/home", msg="B.", prop="¿Reviso?")]])])
    c.revisar()
    assert d == ["A. B. ¿Reviso?"]


def test_g18_espera_a_que_se_pueda_hablar_y_no_duplica_despues():
    libre = [False]
    c, d = centro([Falso("ram", [[inc("ram")], []])], disponible=lambda: libre[0])
    c.revisar()
    assert d == [] and c.estado()["pendientes"] == ["ram"]
    libre[0] = True
    c.revisar()
    assert d == ["ram aviso."] and c.revisar() == "" and len(d) == 1


def test_g18_recuperacion_antes_de_decirlo_no_anuncia_nada():
    libre = [False]
    c, d = centro([Falso("red", [[inc("red")], [inc("red", "recuperado")]])], disponible=lambda: libre[0])
    c.revisar(); c.revisar()
    libre[0] = True
    assert c.revisar() == "" and d == [] and c.estado() == {"activos": [], "pendientes": [], "rondas": 3}


def test_g18_un_monitor_roto_no_frena_a_los_demas():
    class Roto:
        origen = "x"
        def muestrear(self):
            raise RuntimeError("boom")
    c, d = centro([Roto(), Falso("ram", [[inc("ram")]])])
    c.revisar()
    assert d == ["ram aviso."]


def test_g18_reposo_no_habla_ni_toca_el_modelo():
    c, d = centro([Falso("ram", [[]] * 20)])
    for _ in range(20):
        assert c.revisar() == ""
    assert d == [] and c.rondas == 20
    import core.centro_avisos as m
    assert not [l for l in open(m.__file__) if l.startswith(("import", "from")) and ("llm" in l or "ollama" in l)]


def test_g18_hilo_arranca_y_para():
    c, d = centro([Falso("ram", [[inc("ram")]])], intervalo_s=0.01)
    c.iniciar()
    import time
    for _ in range(100):
        if d:
            break
        time.sleep(0.01)
    c.parar()
    assert d == ["ram aviso."]


def test_g18_crear_es_opt_in_y_arma_los_seis_monitores():
    from core import centro_avisos as ca
    class A:
        def activos(self):
            return []
    assert ca.crear({}, A(), print) is None
    c = ca.crear({"monitores_activos": True, "monitor_ram_pct": 80}, A(), lambda t: None)
    assert [m.origen for m in c.monitores] == ["ram", "disco", "cpu", "red", "bateria", "descargas", "agenda"]
    assert c.monitores[0].umbral_pct == 80
    c.revisar()                                                   # lecturas reales: no debe romper
