from core.descargas import MonitorDescargas


class Disco:
    def __init__(self):
        self.parciales, self.finales, self.t = {}, set(), 0.0

    def listar(self, carpetas):
        return dict(self.parciales)

    def monitor(self, **kw):
        return MonitorDescargas(carpetas=["d"], listar=self.listar, existe=lambda r: r in self.finales,
                                reloj=lambda: self.t, **kw)


def test_g16_exito_se_anuncia_una_sola_vez():
    d = Disco()
    m = d.monitor()
    d.parciales["/d/peli.mkv.part"] = 10
    assert m.muestrear() == []
    d.parciales["/d/peli.mkv.part"] = 500
    assert m.muestrear() == []
    del d.parciales["/d/peli.mkv.part"]; d.finales.add("/d/peli.mkv")
    r = m.muestrear()
    assert len(r) == 1 and "Terminó la descarga de peli.mkv" in r[0].mensaje and r[0].detalle["resultado"] == "exito"
    assert m.muestrear() == [] and m.muestrear() == []
    assert m.eventos(r) == [("descarga_termino", "/d/peli.mkv.part#0")]      # el ID es la descarga concreta (ruta + inodo)


def test_g16_cancelada_no_es_exito_ni_dispara_evento():
    d = Disco()
    m = d.monitor()
    d.parciales["/d/a.zip.crdownload"] = 5
    m.muestrear()
    d.parciales.clear()                                   # desapareció y no hay archivo final
    r = m.muestrear()
    assert r[0].detalle["resultado"] == "cancelada" and "Se canceló" in r[0].mensaje
    assert m.eventos(r) == [] and m.muestrear() == []


def test_g16_estancada_avisa_una_vez_y_el_final_se_anuncia_aparte():
    d = Disco()
    m = d.monitor(estancada_s=100)
    d.parciales["/d/x.iso.part"] = 7
    m.muestrear()
    d.t = 99
    assert m.muestrear() == []
    d.t = 150
    r = m.muestrear()
    assert r[0].detalle["resultado"] == "estancada" and m.muestrear() == []     # no repite
    d.parciales["/d/x.iso.part"] = 8                                           # vuelve a crecer
    d.t = 160
    assert m.muestrear() == []
    del d.parciales["/d/x.iso.part"]; d.finales.add("/d/x.iso")
    assert m.muestrear()[0].detalle["resultado"] == "exito"


def test_g16_varias_descargas_y_carpeta_ilegible():
    d = Disco()
    m = d.monitor()
    d.parciales.update({"/d/a.part": 1, "/d/b.part": 1})
    m.muestrear()
    d.parciales.clear(); d.finales.add("/d/a")
    r = m.muestrear()
    assert sorted(i.detalle["resultado"] for i in r) == ["cancelada", "exito"]
    assert MonitorDescargas(carpetas=["/no/existe"]).muestrear() == []


def test_g16_reinicio_con_el_mismo_id_no_duplica_el_trabajo_condicionado(tmp_path):
    from core.trabajos import ColaTrabajos
    cola = ColaTrabajos(tmp_path / "c.db", lambda *a: "ok", lambda x: None)
    i = cola.agregar_condicionado("encargo", "avisar", "descarga_termino")
    d = Disco()
    m = d.monitor()
    d.parciales["/d/f.part"] = 1
    m.muestrear()
    d.parciales.clear(); d.finales.add("/d/f")
    for ev, ident in m.eventos(m.muestrear()):
        assert cola.notificar(ev, ident) == [i]
        assert cola.notificar(ev, ident) == []            # la misma notificación tras un reinicio


def test_g16_frase_cuando_termine_la_descarga_sin_monitor_no_promete(tmp_path):
    """R02: sin el monitor de descargas encendido el agente explica en vez de prometer un aviso que no llegará."""
    import tools
    from types import SimpleNamespace
    from core.trabajos import ColaTrabajos
    import tools.encargar as enc
    r = tools.match_shortcut("Avísame cuando termine la descarga")
    assert r and r[0] == "encargar"
    cola = ColaTrabajos(tmp_path / "c.db", lambda *a: "ok", lambda x: None)
    ctx = SimpleNamespace(trabajos=cola, config={"encargar_activo": True})
    out = enc.handle_encargar(r[1], ctx)
    assert "monitor de descargas está apagado" in out and "Listo" not in out
    assert cola.listar() == []
