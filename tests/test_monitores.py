from core import monitores as mo

GB = 2**30


def meminfo(pct, total=16 * GB, swap=0):
    return {"MemTotal": total, "MemAvailable": int(total * (100 - pct) / 100), "SwapTotal": 8 * GB,
            "SwapFree": 8 * GB - swap}


PROCS = [("firefox", 100, 6 * GB, 5.0), ("systemd", 1, 1 * GB, 0.1), ("code", 200, 3 * GB, 2.0),
         ("llama-server", 300, 2 * GB, 1.0)]


def serie(valores, **kw):
    it = iter(valores)
    return mo.MonitorRAM(leer=lambda: meminfo(next(it)), procesos=lambda *a: PROCS, **kw)


def test_g10_pico_aislado_no_avisa():
    m = serie([50, 99, 50, 50, 98, 50])
    assert [m.muestrear() for _ in range(6)] == [[]] * 6


def test_g10_presion_sostenida_avisa_una_vez_con_procesos_y_solo_propone():
    m = serie([95, 95, 96, 96, 97])
    salidas = [m.muestrear() for _ in range(5)]
    assert salidas[:2] == [[], []]
    inc = salidas[2][0]
    assert inc.origen == "ram" and inc.nivel == "aviso"
    assert "firefox" in inc.mensaje and "systemd" not in inc.mensaje        # protegidos fuera
    assert inc.propuesta == "¿Quieres que cierre firefox?"
    assert salidas[3] == [] and salidas[4] == []                           # no repite mientras dura


def test_g10_critico_swap_recuperacion_y_rearme():
    m = serie([98, 98, 98, 40, 40, 50, 98, 98, 98], sostener=3, recuperar=2)
    m._leer = (lambda it=iter([98, 98, 98, 40, 40, 50, 98, 98, 98]): meminfo(next(it), swap=3 * GB))
    r = [m.muestrear() for _ in range(9)]
    assert r[2][0].nivel == "critico" and "swap" in r[2][0].mensaje
    assert r[4][0].nivel == "recuperado" and r[3] == []
    assert r[8][0].nivel == "critico"                                      # rearmado: nuevo incidente


def test_g10_sin_lectura_no_inventa_incidentes():
    def falla():
        raise OSError
    m = mo.MonitorRAM(leer=falla)
    assert m.muestrear() == [] and m.muestrear() == []
    assert mo.MonitorRAM(leer=lambda: {}).muestrear() == []


def test_g10_nunca_actua_sobre_procesos():
    llamado = []
    m = mo.MonitorRAM(sostener=1, leer=lambda: meminfo(99), procesos=lambda *a: llamado.append(a) or PROCS)
    m.muestrear()
    assert len(llamado) == 1                      # solo consulta; el módulo no tiene forma de matar nada
    assert not hasattr(mo, "kill") and "os.kill" not in open(mo.__file__).read()


def test_lectura_real_no_rompe():
    mo.MonitorRAM().muestrear()
    assert isinstance(mo._leer_procesos("rss", 3), list)
