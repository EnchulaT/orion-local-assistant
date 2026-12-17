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


def disco(libres_por_volumen):
    """libres_por_volumen: dict ruta → lista de GB libres por muestra."""
    idx = {r: iter(v) for r, v in libres_por_volumen.items()}
    actual = {}

    def uso(ruta):
        actual[ruta] = next(idx[ruta])
        return 500 * GB, int(actual[ruta] * GB)
    return uso


def test_g11_cruce_del_umbral_y_recuperacion_con_margen():
    uso = disco({"/": [50, 8, 8, 8, 10.5, 11.5, 12, 12, 8, 8]})
    m = mo.MonitorDisco(rutas=["/"], minimo_gb=10, minimo_pct=0.5, uso=uso, volumen=lambda r: (1,))
    r = [m.muestrear() for _ in range(10)]
    assert r[0] == [] and r[1] == []                      # una muestra mala aún no cuenta
    assert r[2][0].nivel == "aviso" and "8.0 GB" in r[2][0].mensaje and "borraré nada" in r[2][0].propuesta
    assert r[3] == [] and r[4] == []                      # 10,5 GB: sobre el umbral pero sin margen del 10 %
    assert r[5] == [] and r[6][0].nivel == "recuperado"
    assert r[9][0].nivel == "aviso"                       # se rearmó y vuelve a avisar


def test_g11_volumenes_independientes_y_mismo_disco_no_duplica():
    uso = disco({"/": [50, 50, 50], "/home": [5, 5, 5], "/boot": [1, 1, 1]})
    vol = {"/": (1,), "/home": (2,), "/boot": (2,)}.get          # /boot comparte disco con /home
    m = mo.MonitorDisco(rutas=["/", "/home", "/boot"], minimo_gb=10, minimo_pct=0.5, uso=uso, volumen=vol)
    m.muestrear()
    salidas = m.muestrear()
    assert [i.clave for i in salidas] == ["disco:/home"]


def test_g11_critico_una_sola_vez_y_ruta_inexistente_se_ignora():
    uso = disco({"/": [4, 4, 4, 3, 3]})
    m = mo.MonitorDisco(rutas=["/", "/no-existe"], minimo_gb=10, minimo_pct=0.5, sostener=1, uso=uso,
                        volumen=lambda r: (1,) if r == "/" else None)
    niveles = [[i.nivel for i in m.muestrear()] for _ in range(5)]
    assert niveles[0] == ["aviso"] and niveles[1] == ["critico"] and niveles[2:] == [[], [], []]


def test_g11_no_toca_archivos():
    assert "unlink" not in open(mo.__file__).read() and "rmtree" not in open(mo.__file__).read()


def test_g11_lectura_real():
    assert isinstance(mo.MonitorDisco().muestrear(), list)


def cpu_serie(muestras, **kw):
    """muestras: lista de dicts pid → (nombre, ticks). Reloj: 10 s por muestra; 100 ticks/s."""
    it, reloj = iter(muestras), iter(range(0, 1000, 10))
    return mo.MonitorCPU(leer=lambda: next(it), reloj=lambda: next(reloj), **kw)


def acumulado(pct, n, base=0, dt=10, hz=100):
    return [base + int(pct / 100 * hz * dt * i) for i in range(n)]


def test_g12_consumo_sostenido_avisa_una_vez_y_solo_propone():
    t = acumulado(95, 8)
    m = cpu_serie([{7: ("minero", t[i]), 8: ("bash", 5)} for i in range(8)], sostener=3)
    r = [m.muestrear() for _ in range(8)]
    assert r[0] == [] and r[1] == [] and r[2] == []        # la 1.ª solo fija la base; luego 3 muestras sostenidas
    assert r[3][0].nivel == "aviso" and "minero" in r[3][0].mensaje and "95%" in r[3][0].mensaje
    assert r[3][0].propuesta == "¿Quieres que cierre minero?" and all(x == [] for x in r[4:])


def test_g12_pico_corto_no_avisa():
    ticks = [0, 950, 950, 1900, 1900, 1900]                # 95 % una muestra de cada dos
    m = cpu_serie([{7: ("compilador", x)} for x in ticks], sostener=3)
    assert all(m.muestrear() == [] for _ in ticks)


def test_g12_proceso_que_desaparece_durante_el_incidente_se_da_por_terminado():
    t = acumulado(99, 6)
    muestras = [{7: ("minero", t[i])} for i in range(4)] + [{}, {}]
    m = cpu_serie(muestras, sostener=2)
    r = [m.muestrear() for _ in range(6)]
    assert r[2][0].nivel == "aviso" and r[4][0].nivel == "recuperado" and "terminó" in r[4][0].mensaje
    assert r[5] == []


def test_g12_protegidos_ignorados_y_recuperacion_por_calma():
    t = acumulado(99, 4) + [x + 396 for x in [0, 0, 0, 0]]
    m = cpu_serie([{7: ("app", t[i]), 1: ("systemd", i * 1000)} for i in range(8)], sostener=2, recuperar=2)
    r = [m.muestrear() for _ in range(8)]
    assert all("systemd" not in i.mensaje for lista in r for i in lista)
    assert r[2][0].nivel == "aviso" and r[5][0].nivel == "recuperado"


def test_g12_lectura_real_y_pid_reutilizado():
    m = mo.MonitorCPU()
    assert m.muestrear() == [] and isinstance(m.muestrear(), list)
    it = iter([{7: ("a", 0)}, {7: ("b", 99999)}])
    m = mo.MonitorCPU(leer=lambda: next(it), reloj=iter([0, 10]).__next__, sostener=1)
    m.muestrear()
    assert m.muestrear() == []                              # otro nombre con el mismo pid: no se compara


def red_serie(estados, **kw):
    it, reloj = iter(estados), iter(range(0, 10000, 30))
    return mo.MonitorRed(leer=lambda: {"conectada": next(it)}, reloj=lambda: next(reloj), **kw)


def test_g13_caida_transitoria_no_avisa():
    m = red_serie([True, False, False, True, True, False, True, True])
    assert all(m.muestrear() == [] for _ in range(8))


def test_g13_caida_persistente_avisa_una_vez_y_recuperacion_dice_cuanto_duro():
    m = red_serie([True, False, False, False, False, False, True, True, True], sostener=3, recuperar=2)
    r = [m.muestrear() for _ in range(9)]
    assert r[3][0].nivel == "aviso" and "Perdí la conexión" in r[3][0].mensaje and "sin red" not in r[3][0].mensaje
    assert r[4] == [] and r[5] == [] and r[6] == []
    assert r[7][0].nivel == "recuperado" and "minuto" in r[7][0].mensaje and r[8] == []


def test_g13_se_rearma_tras_recuperarse():
    m = red_serie([False, False, False, True, True, False, False, False], sostener=3)
    r = [m.muestrear() for _ in range(8)]
    assert r[2][0].nivel == "aviso" and r[4][0].nivel == "recuperado" and r[7][0].nivel == "aviso"


def test_g13_lectura_fallida_o_rota_no_inventa_cortes():
    def falla():
        raise OSError
    m = mo.MonitorRed(leer=falla)
    assert m.muestrear() == []
    assert mo.MonitorRed(leer=lambda: None).muestrear() == []


def test_g13_no_genera_trafico():
    fuente = open(mo.__file__).read()
    import re
    importados = set(re.findall(r"^\s*(?:import|from)\s+(\w+)", fuente, re.M))
    assert not importados & {"socket", "urllib", "requests", "http", "ssl", "asyncio"}
    assert set(mo._leer_red()) == {"conectada", "interfaz"}


def test_g17_proximas_y_vencidas_con_reloj_simulado_sin_duplicar_al_vigilante():
    import datetime as dt
    t0 = dt.datetime(2026, 12, 17, 9, 0)
    hora = [t0]
    iso = lambda m: (t0 + dt.timedelta(minutes=m)).isoformat(timespec="minutes")
    recs = [
        {"id": "a", "texto": "llamar al médico", "cuando": iso(10), "avisado": False, "hecho": False},
        {"id": "b", "texto": "pagar la luz", "cuando": iso(-60), "avisado": False, "hecho": False},
        {"id": "c", "texto": "ya dicho", "cuando": iso(-60), "avisado": True, "hecho": False},
        {"id": "d", "texto": "en vuelo", "cuando": iso(-60), "avisado": False, "hecho": False,
         "entregas": {"voz": {"ocurrencia": iso(-60), "estado": "enviando"}}},
        {"id": "e", "texto": "lejano", "cuando": iso(300), "avisado": False, "hecho": False},
        {"id": "f", "texto": "hecho", "cuando": iso(-90), "avisado": False, "hecho": True},
        {"id": "g", "texto": "reciente", "cuando": iso(-5), "avisado": False, "hecho": False},   # el vigilante aún puede
    ]
    m = mo.MonitorAgenda(lambda: recs, lambda: hora[0])
    r = m.muestrear()
    assert sorted(i.detalle["id"] for i in r) == ["a", "b"]
    textos = {i.detalle["id"]: i for i in r}
    assert "En 10 minutos: llamar al médico" in textos["a"].mensaje and "Se te pasó: pagar la luz" in textos["b"].mensaje
    assert m.muestrear() == []                                    # cada ocurrencia, una vez
    hora[0] = t0 + dt.timedelta(minutes=45)                       # g ahora lleva 50 min vencido
    assert sorted(i.detalle["id"] for i in m.muestrear()) == ["a", "g"]       # a se venció sin avisarse; g pasó los 30 min
    recs[1]["cuando"] = iso(2000)                                 # b reprogramado: ocurrencia nueva, no vencida
    assert all(i.detalle["id"] != "b" for i in m.muestrear())


def test_g17_fecha_rota_o_fallo_del_almacen_no_rompen():
    import datetime as dt
    ahora = lambda: dt.datetime(2026, 12, 17, 9, 0)
    assert mo.MonitorAgenda(lambda: [{"id": "x", "texto": "t", "cuando": "no-fecha"}], ahora).muestrear() == []
    def falla():
        raise RuntimeError
    assert mo.MonitorAgenda(falla, ahora).muestrear() == []


def bateria(lecturas, **kw):
    it = iter(lecturas)
    return mo.MonitorBateria(leer=lambda: next(it), **kw)


def b(pct, cargando=False, hay=True):
    return {"hay": hay, "pct": pct, "cargando": cargando}


def test_g09_avisa_una_vez_al_bajar_del_umbral_y_otra_al_ser_critica():
    m = bateria([b(50), b(19), b(18), b(9), b(8)])
    r = [m.muestrear() for _ in range(5)]
    assert r[0] == [] and r[2] == [] and r[4] == []
    assert [i.nivel for i in r[1]] == ["aviso"] and [i.nivel for i in r[3]] == ["critico"]


def test_g09_cargando_no_avisa_y_conectar_rearma():
    m = bateria([b(5, cargando=True), b(15), b(15, cargando=True), b(14)])
    assert m.muestrear() == []
    assert [i.nivel for i in m.muestrear()] == ["aviso"]
    assert [i.nivel for i in m.muestrear()] == ["recuperado"]
    assert [i.nivel for i in m.muestrear()] == ["aviso"]            # rearmada: vuelve a avisar


def test_g09_oscilar_en_el_borde_no_repite():
    m = bateria([b(19), b(21), b(19), b(20), b(19)])
    assert [bool(m.muestrear()) for _ in range(5)] == [True, False, False, False, False]


def test_g09_subir_cinco_puntos_rearma():
    m = bateria([b(19), b(25), b(19)])
    assert [i.nivel for i in m.muestrear()] == ["aviso"]
    assert [i.nivel for i in m.muestrear()] == ["recuperado"]
    assert [i.nivel for i in m.muestrear()] == ["aviso"]


def test_g09_sin_bateria_o_lectura_invalida_no_hay_incidentes():
    assert bateria([b(None, hay=False), b(None)]).muestrear() == []
    assert mo.MonitorBateria(leer=lambda: None).muestrear() == []
    def falla():
        raise OSError
    assert mo.MonitorBateria(leer=falla).muestrear() == []
    assert mo.MonitorBateria(leer=lambda: {"hay": True}).muestrear() == []


def test_g09_la_lectura_real_no_rompe():
    assert isinstance(mo.MonitorBateria().muestrear(), list)
