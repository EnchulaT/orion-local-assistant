"""D23: la vista de agenda del tablero sobre el mismo almacén; edición, estado y vencimientos, y las 7 situaciones de D4."""
import datetime as dt
import json
import urllib.error
import urllib.request

import pytest

from core import agenda_vista as av
from core.agenda_sqlite import AlmacenSQLite
from core.recordatorios import interpretar
from tools.recordatorios import Vigilante
from ui.tablero import Tablero

AHORA = dt.datetime(2026, 12, 4, 10, 30)


@pytest.fixture
def almacen(tmp_path):
    return AlmacenSQLite(str(tmp_path / "r.db"))


def agregar(almacen, texto, cuando="mañana a las 3"):
    return almacen.agregar(interpretar(f"recuérdame {cuando} {texto}", AHORA), AHORA)


def test_d23_listar_estado_vencimiento_y_orden(almacen):
    pasado = agregar(almacen, "sacar la ropa", "en 20 minutos")
    futuro = agregar(almacen, "pagar el arriendo", "el viernes")
    sin = almacen.agregar(interpretar("agrega comprar pan a mis pendientes", AHORA), AHORA)
    hecho = agregar(almacen, "llamar al banco", "mañana")
    almacen.marcar(hecho.id, motivo="completado", hecho=True)
    filas = av.listar(almacen, AHORA + dt.timedelta(minutes=30))
    por_id = {f["id"]: f for f in filas}
    assert por_id[pasado.id]["estado"] == "vencido" and "hace" in por_id[pasado.id]["vence"]
    assert por_id[futuro.id]["estado"] == "pendiente" and por_id[sin.id]["vence"] == "sin fecha"
    assert por_id[hecho.id]["estado"] == "hecho"
    assert [f["id"] for f in filas][:3] == [pasado.id, futuro.id, sin.id] and filas[-1]["id"] == hecho.id


def test_d23_editar_texto_y_fecha_persiste_y_rehabilita_el_aviso(almacen):
    r = agregar(almacen, "sacar la ropa", "en 20 minutos")
    almacen.marcar(r.id, avisado=True, entregas={"voz": {"ocurrencia": r.cuando, "estado": "entregado"}})
    fila = next(f for f in av.listar(almacen, AHORA) if f["id"] == r.id)
    nueva = av.editar(almacen, r.id, fila["version"], {"texto": "  sacar   la ropa seca ", "cuando": "2026-12-05T18:00"}, AHORA)
    assert nueva["texto"] == "sacar la ropa seca" and nueva["cuando"] == "2026-12-05T18:00" and nueva["estado"] == "pendiente"
    assert nueva["entregas"] == {"visual": None, "voz": None}
    recargado = AlmacenSQLite(almacen.ruta).activos()[0]                    # «recarga»: lo guardado
    assert (recargado.texto, recargado.cuando, recargado.avisado) == ("sacar la ropa seca", "2026-12-05T18:00", False)
    assert almacen.historial(r.id)[-1]["motivo"] == "editado en el tablero"


def test_d23_conflicto_si_cambio_por_voz_mientras_se_editaba(almacen):
    r = agregar(almacen, "sacar la ropa")
    version = next(f for f in av.listar(almacen, AHORA) if f["id"] == r.id)["version"]
    almacen.marcar(r.id, motivo="pospuesto", cuando="2026-12-05T17:00")           # alguien lo pospone por voz
    with pytest.raises(av.VersionVieja):
        av.editar(almacen, r.id, version, {"texto": "otra cosa"}, AHORA)
    assert almacen.activos()[0].texto == "sacar la ropa" and almacen.activos()[0].cuando == "2026-12-05T17:00"


def test_d23_validaciones_y_marcar_hecho_no_dispara_nada(almacen):
    r = agregar(almacen, "tarea")
    v = lambda: next(f for f in av.listar(almacen, AHORA) if f["id"] == r.id)["version"]
    for malo in ({"texto": "  "}, {"texto": "x" * 301}, {"cuando": "ayer"}, {}, {"id": "otro"}, {"avisado": True}):
        with pytest.raises(ValueError):
            av.editar(almacen, r.id, v(), malo, AHORA)
    with pytest.raises(KeyError):
        av.editar(almacen, "nada", "x", {"texto": "a"}, AHORA)
    fila = av.editar(almacen, r.id, v(), {"hecho": True}, AHORA)
    assert fila["estado"] == "hecho" and almacen.activos() == []
    assert av.editar(almacen, r.id, fila["version"], {"hecho": False}, AHORA)["estado"] == "pendiente"


# ---- las siete situaciones de D4, vistas desde la agenda --------------------------------------------------------------
class Presencia:
    def __init__(self):
        self.esta, self.ventana = True, ("", "")

    def actualizar(self):
        pass

    def presente(self):
        return self.esta

    def marcar_actividad(self):
        self.esta = True


def montar(almacen, texto="sacar la ropa", cuando="en 20 minutos"):
    r = agregar(almacen, texto, cuando)
    estado = {"hora": AHORA, "voz": True}
    vistos, dichos, pres = [], [], Presencia()
    v = Vigilante(almacen, dichos.append, pres, resumen_del_dia=False, reloj=lambda: estado["hora"],
                  mostrar=lambda t, k: vistos.append(t) or True, disponible=lambda: estado["voz"])
    vista = lambda: next(f for f in av.listar(almacen, estado["hora"]) if f["id"] == r.id)
    return r, v, estado, pres, vistos, dichos, vista


def llega_la_hora(estado):
    estado["hora"] = AHORA + dt.timedelta(minutes=21)


@pytest.mark.parametrize("situacion", ["trabajando", "musica"])
def test_d23_d4_trabajando_o_con_musica_aviso_visual_y_hablado_a_la_hora(almacen, situacion):
    r, v, estado, pres, vistos, dichos, vista = montar(almacen)
    llega_la_hora(estado)
    v.revisar()
    assert vista()["entregas"] == {"visual": "entregado", "voz": "entregado"} and vista()["estado"] == "avisado"
    assert len(vistos) == 1 and len(dichos) == 1


@pytest.mark.parametrize("situacion", ["video", "conversando", "silencio"])
def test_d23_d4_voz_espera_pero_lo_visual_sale_a_la_hora_y_se_dice_al_liberarse(almacen, situacion):
    r, v, estado, pres, vistos, dichos, vista = montar(almacen)
    estado["voz"] = False                                    # vídeo en marcha / turno en curso / silencio explícito
    llega_la_hora(estado)
    v.revisar()
    assert vista()["entregas"] == {"visual": "entregado", "voz": None} and vista()["estado"] == "vencido" and dichos == []
    v.revisar()
    assert len(vistos) == 1                                  # no repite lo visual mientras espera
    estado["voz"] = True                                     # terminó / se pausó / acabó el silencio
    v.revisar()
    assert vista()["entregas"] == {"visual": "entregado", "voz": "entregado"} and len(dichos) == 1


def test_d23_d4_ausente_visual_a_la_hora_y_voz_al_regresar(almacen):
    r, v, estado, pres, vistos, dichos, vista = montar(almacen)
    pres.esta = False
    llega_la_hora(estado)
    v.revisar()
    assert vista()["entregas"] == {"visual": "entregado", "voz": None} and dichos == []
    pres.esta = True
    v.revisar()
    assert vista()["estado"] == "avisado" and len(dichos) == 1


def test_d23_d4_computador_suspendido_todo_al_reanudar_sin_perder_nada(almacen):
    r, v, estado, pres, vistos, dichos, vista = montar(almacen)
    v.revisar()                                              # antes de suspender: nada que avisar
    assert vista()["estado"] == "pendiente"
    estado["hora"] = AHORA + dt.timedelta(hours=5)           # la suspensión cruza el plazo (no hubo revisiones)
    assert vista()["estado"] == "vencido"                   # la agenda ya lo muestra vencido aunque no se haya avisado
    v.revisar()                                              # al reanudar
    assert vista()["entregas"] == {"visual": "entregado", "voz": "entregado"} and len(dichos) == 1
    assert "hace" in dichos[0] or "te tocaba" in dichos[0]


def test_d23_avisar_nunca_completa_la_tarea(almacen):
    r, v, estado, pres, vistos, dichos, vista = montar(almacen)
    llega_la_hora(estado)
    v.revisar()
    assert vista()["estado"] == "avisado" and almacen.activos()[0].hecho is False


# ---- el tablero --------------------------------------------------------------------------------------------------------
def test_d23_tablero_lista_y_edita_la_agenda_por_http(tmp_path, almacen):
    r = agregar(almacen, "sacar la ropa")
    tab = Tablero(0, str(tmp_path / "t.jsonl"), None, None, None, almacen).iniciar()
    try:
        p = tab.httpd.server_port

        def post(cuerpo, origen=True):
            cab = {"Content-Type": "application/json", **({"Origin": f"http://127.0.0.1:{p}"} if origen else {})}
            req = urllib.request.Request(f"http://127.0.0.1:{p}/agenda", json.dumps(cuerpo).encode(), cab, method="POST")
            try:
                with urllib.request.urlopen(req) as x:
                    return x.status, json.loads(x.read())
            except urllib.error.HTTPError as e:
                cuerpo = e.read()
                return e.code, (json.loads(cuerpo) if cuerpo.startswith(b"{") else {})

        fila = tab.datos()["agenda"][0]
        assert fila["id"] == r.id and fila["estado"] in ("pendiente", "vencido")
        codigo, cuerpo = post({"id": r.id, "version": fila["version"], "cambios": {"texto": "sacar la ropa seca"}})
        assert codigo == 200 and cuerpo["fila"]["texto"] == "sacar la ropa seca"
        assert tab.datos()["agenda"][0]["texto"] == "sacar la ropa seca"                  # recarga
        codigo, cuerpo = post({"id": r.id, "version": fila["version"], "cambios": {"texto": "viejo"}})   # versión vieja
        assert codigo == 409 and "recarga" in cuerpo["error"]
        assert post({"id": r.id, "version": "x", "cambios": {"texto": "a"}}, origen=False)[0] == 403
        assert post({"id": "no", "version": "x", "cambios": {"texto": "a"}})[0] == 400
    finally:
        tab.detener()
