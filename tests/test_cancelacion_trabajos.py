"""R03: consulta y cancelación de trabajos desde la voz (herramientas) y el tablero."""
import json
import threading
import urllib.request
from types import SimpleNamespace

import pytest

import tools
import tools.encargar as enc
from core.permisos import Permisos
from core.trabajos import ColaTrabajos
from ui.tablero import Tablero


@pytest.fixture
def cola(tmp_path):
    dicho = []
    c = ColaTrabajos(tmp_path / "c.db", lambda tipo, texto, datos: "resultado de " + texto, dicho.append)
    c.dicho = dicho
    return c


def ctx(cola):
    return SimpleNamespace(trabajos=cola, config={"encargar_activo": True})


def decir(nombre, args, cola):
    return {"cancelar_encargo": enc.handle_cancelar_encargo, "descartar_encargo": enc.handle_descartar_encargo}[nombre](args, ctx(cola))


def test_r03_las_frases_llegan_a_las_herramientas_con_id_o_ultimo():
    assert tools.match_shortcut("cancela el encargo 5") == ("cancelar_encargo", {"id": "5"})
    assert tools.match_shortcut("cancela el último encargo")[0] == "cancelar_encargo"
    assert tools.match_shortcut("cancela mi encargo") == ("cancelar_encargo", {})
    assert tools.match_shortcut("descarta el resultado del encargo 3") == ("descartar_encargo", {"id": "3"})
    assert tools.match_shortcut("descarta el encargo")[0] == "descartar_encargo"


def test_r03_pendiente_y_en_espera_se_detienen_y_no_corren(cola):
    a = cola.agregar("encargo", "uno")
    b = cola.agregar_condicionado("encargo", "dos", "ev")
    assert cola.cancelar_detallado(a) == {"resultado": "detenido", "antes": "pendiente"}
    assert cola.cancelar_detallado(b) == {"resultado": "detenido", "antes": "esperando"}
    assert not cola.paso() and cola.notificar("ev") == [] and cola.activos() == []
    assert not cola.dicho


def test_r03_doble_cancelacion_y_cancelar_lo_inexistente(cola):
    a = cola.agregar("encargo", "uno")
    assert cola.cancelar(a) and not cola.cancelar(a)
    assert cola.cancelar_detallado(a)["resultado"] == "ya_cancelado"
    assert cola.cancelar_detallado(999)["resultado"] == "no_existe"
    assert "ya estaba cancelado" in decir("cancelar_encargo", {"id": "1"}, cola)


def test_r03_cancelar_mientras_corre_descarta_el_resultado_y_no_anuncia_exito(tmp_path):
    dentro, seguir, dicho = threading.Event(), threading.Event(), []

    def lento(tipo, texto, datos):
        dentro.set()
        seguir.wait(5)
        return "terminé"
    c = ColaTrabajos(tmp_path / "c.db", lento, dicho.append)
    i = c.agregar("encargo", "x")
    h = threading.Thread(target=c.paso)
    h.start()
    assert dentro.wait(5)
    msg = decir("cancelar_encargo", {"id": str(i)}, c)
    assert "no puedo frenarlo" in msg and "Descarto su resultado" in msg
    seguir.set(); h.join()
    assert c.consultar(i)["estado"] == "cancelado" and c.consultar(i)["resultado"] == "Cancelado"
    assert c.entregar() == 0 and not dicho


def test_r03_cancelar_despues_de_terminar_no_cancela_y_ofrece_descartar(cola):
    i = cola.agregar("encargo", "x")
    assert cola.paso()
    cola.dicho.clear()
    r = decir("cancelar_encargo", {"id": str(i)}, cola)
    assert "ya terminó" in r and cola.consultar(i)["estado"] == "hecho"
    assert "Listo, descarté" in decir("descartar_encargo", {"id": str(i)}, cola)
    assert cola.consultar(i)["estado"] == "descartado" and cola.entregar() == 0


def test_r03_descartar_un_activo_no_lo_toca(cola):
    i = cola.agregar("encargo", "x")
    r = decir("descartar_encargo", {"id": str(i)}, cola)
    assert "solo puedo descartar" in r and cola.consultar(i)["estado"] == "pendiente"


def test_r03_carrera_cancelar_contra_finalizar_deja_un_unico_estado_coherente(tmp_path):
    for _ in range(25):
        c = ColaTrabajos(tmp_path / f"c{_}.db", lambda *a: "ok", lambda x: None)
        i = c.agregar("encargo", "x")
        barrera = threading.Barrier(2)
        res = {}

        def correr():
            barrera.wait(); c.paso()

        def cancelar():
            barrera.wait(); res["r"] = c.cancelar_detallado(i)["resultado"]
        hs = [threading.Thread(target=correr), threading.Thread(target=cancelar)]
        [h.start() for h in hs]; [h.join() for h in hs]
        estado = c.consultar(i)["estado"]
        # o se canceló (detenido/descartado) y NO queda «hecho», o terminó y el cancelar lo vio terminado
        assert (res["r"] in ("detenido", "descartado") and estado == "cancelado") or (res["r"] == "terminado" and estado == "hecho")


def test_r03_evento_tardio_no_revive_un_encargo_cancelado(cola):
    i = cola.agregar_condicionado("encargo", "x", "ev")
    cola.cancelar(i)
    assert cola.notificar("ev", "e1") == [] and cola.consultar(i)["estado"] == "cancelado" and not cola.paso()


def test_r03_reinicio_no_reactiva_ni_anuncia_lo_cancelado(tmp_path):
    a = ColaTrabajos(tmp_path / "c.db", lambda *x: "ok", lambda x: None)
    i, j, k = a.agregar("encargo", "a"), a.agregar_condicionado("encargo", "b", "ev"), a.agregar("encargo", "c")
    a.cancelar(i); a.cancelar(j)
    dicho = []
    b = ColaTrabajos(tmp_path / "c.db", lambda *x: "ok", dicho.append)
    assert b.recuperar() == {} and b.notificar("ev") == []
    assert [t["estado"] for t in (b.consultar(i), b.consultar(j))] == ["cancelado", "cancelado"]
    assert b.paso() and b.consultar(k)["estado"] == "hecho" and not b.paso() and len(dicho) == 1 and "c" in dicho[0] and b.entregar() == 0


def test_r03_resolver_id_ultimo_y_unico_sin_adivinar(cola):
    assert cola.resolver()[0] == "ninguno" and cola.resolver("ultimo")[0] == "ninguno"
    a = cola.agregar("encargo", "a")
    assert cola.resolver()[1]["id"] == a
    b = cola.agregar_condicionado("encargo", "b", "ev")
    caso, lista = cola.resolver()
    assert caso == "varios" and [t["id"] for t in lista] == [a, b]
    msg = decir("cancelar_encargo", {}, cola)
    assert "varios encargos activos" in msg and str(a) in msg and str(b) in msg and len(cola.activos()) == 2   # no canceló nada
    assert cola.resolver("ultimo")[1]["id"] == b and cola.resolver(a)[1]["id"] == a and cola.resolver(77) == ("no_existe", 77)
    cola.agregar("memoria", "recuerdo")
    assert cola.resolver(4, "encargo")[0] == "no_existe"                  # un ID de otro tipo no es un encargo


def test_r03_ultimo_es_el_ultimo_pedido_aunque_ya_haya_terminado(cola):
    a = cola.agregar("encargo", "viejo")
    b = cola.agregar("encargo", "nuevo")
    cola.paso(); cola.paso()
    r = decir("cancelar_encargo", {"ref": "último"}, cola)
    assert f"encargo {b} ya terminó" in r                                # no cancela otro más viejo por error
    assert cola.consultar(a)["estado"] == "hecho"


def test_r03_estado_cuenta_todos_los_estados_sin_romperse(cola):
    assert "No veo encargos" in enc.estado_trabajos(ctx(cola))
    a = cola.agregar_condicionado("encargo", "x", "ev")
    assert "esperando" in enc.estado_trabajos(ctx(cola))
    cola.cancelar(a)
    assert "cancelado" in enc.estado_trabajos(ctx(cola))
    cola.agregar("encargo", "y"); cola.agregar("encargo", "z")
    assert "2 encargos activos" in enc.estado_trabajos(ctx(cola))
    for estado in ("falló", "descartado", "revisar"):
        i = cola.agregar("encargo", estado)
        with cola._db() as db:
            db.execute("UPDATE trabajos SET estado=? WHERE id=?", (estado, i))
    assert enc.estado_trabajos(ctx(cola))


def test_r03_permisos_cancelar_exige_voz_verificada_o_pantalla():
    pedidos = []
    p = Permisos({"internet": True}, pantalla=lambda n, a, o: pedidos.append(n) or True)
    p.iniciar("COLA")
    assert p.decidir("cancelar_encargo", {}) == "pantalla" and p.decidir("descartar_encargo", {}) == "pantalla"
    assert pedidos == ["cancelar_encargo", "descartar_encargo"]
    p2 = Permisos({"internet": True}, pantalla=lambda n, a, o: False)
    p2.iniciar("REMOTO")
    assert p2.decidir("cancelar_encargo", {}) == "denegado"
    p3 = Permisos({"internet": True}, pantalla=lambda n, a, o: False)
    p3.verificar = lambda: True
    assert p3.decidir("cancelar_encargo", {}) == "voz"


def _http(t, ruta, cuerpo, origen=True):
    puerto = t.httpd.server_port
    cab = {"Content-Type": "application/json"}
    if origen:
        cab["Origin"] = f"http://127.0.0.1:{puerto}"
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", json.dumps(cuerpo).encode(), cab, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


def test_r03_tablero_cancela_y_descarta_por_http(tmp_path, cola):
    t = Tablero(0, str(tmp_path / "t.jsonl"), cola).iniciar()
    try:
        a = cola.agregar("encargo", "uno")
        assert _http(t, "/trabajo", {"id": a, "accion": "cancelar"}, origen=False)[0] == 403
        st, r = _http(t, "/trabajo", {"id": a, "accion": "cancelar"})
        assert st == 200 and r["resultado"] == "detenido" and cola.consultar(a)["estado"] == "cancelado"
        assert _http(t, "/trabajo", {"id": a, "accion": "cancelar"})[1]["resultado"] == "ya_cancelado"
        assert _http(t, "/trabajo", {"id": 999, "accion": "cancelar"})[0] == 400
        assert _http(t, "/trabajo", {"id": a, "accion": "borrar"})[0] == 400
        b = cola.agregar("encargo", "dos"); cola.paso()
        assert _http(t, "/trabajo", {"id": b, "accion": "descartar"})[1]["resultado"] == "descartado"
        assert _http(t, "/trabajo", {"id": b, "accion": "descartar"})[1]["resultado"] == "sin_resultado"
    finally:
        t.detener()
