"""R02: encargo condicionado y monitor de descargas conectados por el servicio real (CentroAvisos), sin llamar a
`notificar` a mano. Usa archivos .part temporales de verdad."""
import threading
from types import SimpleNamespace

import pytest

from core.centro_avisos import CentroAvisos, crear
from core.descargas import MonitorDescargas, publicar_en_cola
from core.trabajos import ColaTrabajos
import tools.encargar as enc


@pytest.fixture
def entorno(tmp_path):
    carpeta = tmp_path / "Descargas"
    carpeta.mkdir()
    dicho = []
    hechos = []
    cola = ColaTrabajos(tmp_path / "c.db", lambda tipo, texto, datos: hechos.append(texto) or "ok", lambda x: None)
    mon = MonitorDescargas(carpetas=[str(carpeta)], estancada_s=3600)
    centro = CentroAvisos([mon], dicho.append, suscriptores=[lambda o, inc: publicar_en_cola(cola, inc) if o == "descargas" else None])
    ctx = SimpleNamespace(trabajos=cola, centro_avisos=centro, config={"encargar_activo": True})
    return SimpleNamespace(carpeta=carpeta, cola=cola, mon=mon, centro=centro, ctx=ctx, dicho=dicho, hechos=hechos)


def parcial(e, nombre):
    (e.carpeta / (nombre + ".part")).write_bytes(b"x")


def terminar(e, nombre):
    (e.carpeta / (nombre + ".part")).unlink()
    (e.carpeta / nombre).write_bytes(b"final")


def test_r02_dos_descargas_simultaneas_solo_se_libera_el_encargo_correcto_una_vez(entorno):
    e = entorno
    parcial(e, "pelicula.mkv"); parcial(e, "musica.zip")
    out = enc.handle_encargar({"tarea": "avísame cuando termine la descarga de la pelicula"}, e.ctx)
    assert "pelicula.mkv" in out and out.startswith("SAY::Listo")
    out2 = enc.handle_encargar({"tarea": "avísame cuando termine la descarga de musica"}, e.ctx)
    assert "musica.zip" in out2
    esperando = e.cola.listar("esperando")
    assert len(esperando) == 2 and not e.cola.paso()
    terminar(e, "musica.zip")
    e.centro.revisar()
    assert [t["estado"] for t in e.cola.listar("esperando")] == ["esperando"]       # la de la película sigue esperando
    assert e.cola.paso() and len(e.hechos) == 1 and "musica.zip" in e.hechos[0] and "pelicula" not in e.hechos[0]
    e.centro.revisar(); e.centro.revisar()
    assert not e.cola.paso() and len(e.cola.listar("esperando")) == 1               # nada se libera dos veces
    terminar(e, "pelicula.mkv")
    e.centro.revisar()
    assert e.cola.paso() and e.cola.listar("esperando") == []


def test_r02_cancelacion_cancela_el_encargo_y_el_centro_lo_dice(entorno):
    e = entorno
    parcial(e, "iso.img")
    enc.handle_encargar({"tarea": "avísame cuando termine la descarga"}, e.ctx)
    (e.carpeta / "iso.img.part").unlink()              # se canceló: no hay archivo final
    e.centro.revisar()
    assert not e.cola.paso() and e.cola.listar("cancelado") and not e.cola.listar("esperando")
    assert any("canceló" in d for d in e.dicho)


def test_r02_estancada_se_avisa_pero_el_encargo_sigue_esperando(entorno):
    e = entorno
    e.mon.estancada_s = 0
    parcial(e, "grande.bin")
    enc.handle_encargar({"tarea": "avísame cuando termine la descarga"}, e.ctx)
    e.centro.revisar(); e.centro.revisar()
    assert any("sin avanzar" in d for d in e.dicho) and len(e.cola.listar("esperando")) == 1 and not e.cola.paso()


def test_r02_varias_descargas_sin_nombre_pregunta_y_no_promete(entorno):
    e = entorno
    parcial(e, "a.iso"); parcial(e, "b.iso")
    out = enc.handle_encargar({"tarea": "avísame cuando termine la descarga"}, e.ctx)
    assert "¿De cuál" in out and "a.iso" in out and "b.iso" in out and e.cola.listar() == []


def test_r02_sin_descargas_en_curso_no_promete(entorno):
    out = enc.handle_encargar({"tarea": "avísame cuando termine la descarga"}, entorno.ctx)
    assert "No veo ninguna descarga" in out and entorno.cola.listar() == []


def test_r02_repetir_la_peticion_no_duplica_el_encargo(entorno):
    e = entorno
    parcial(e, "x.iso")
    for _ in range(3):
        enc.handle_encargar({"tarea": "avísame cuando termine la descarga"}, e.ctx)
    assert len(e.cola.listar()) == 1


def test_r02_reinicio_con_el_mismo_parcial_sigue_el_mismo_encargo_y_no_duplica(entorno, tmp_path):
    e = entorno
    parcial(e, "z.iso")
    enc.handle_encargar({"tarea": "avísame cuando termine la descarga"}, e.ctx)
    # «reinicio»: monitor y centro nuevos sobre la misma cola y la misma carpeta
    mon2 = MonitorDescargas(carpetas=[str(e.carpeta)], estancada_s=3600)
    centro2 = CentroAvisos([mon2], lambda t: None, suscriptores=[lambda o, inc: publicar_en_cola(e.cola, inc)])
    centro2.revisar()
    terminar(e, "z.iso")
    centro2.revisar()
    assert e.cola.paso() and not e.cola.listar("esperando")
    centro2.revisar()
    assert not e.cola.paso()


def test_r02_crear_conecta_la_cola_al_centro_real():
    cola = SimpleNamespace(notificar=lambda *a: [], cancelar_esperando=lambda *a: [])
    centro = crear({"monitores_activos": True}, SimpleNamespace(activos=lambda: []), lambda t: None, trabajos=cola)
    assert centro.suscriptores and any(m.origen == "descargas" for m in centro.monitores)
    assert crear({"monitores_activos": False}, None, None, trabajos=cola) is None


def test_r02_agent_pasa_la_cola_al_centro_de_avisos():
    import inspect, agent
    assert "trabajos=self.trabajos" in inspect.getsource(agent.BotGUI._iniciar_servicios_locales)


def test_r02_insercion_condicionada_es_atomica_con_dos_hilos_y_clave_repetida(tmp_path):
    cola = ColaTrabajos(tmp_path / "c.db", lambda *a: "ok", lambda x: None)
    visto_pendiente = []
    parar = threading.Event()

    def vigilar():
        while not parar.is_set():
            visto_pendiente.extend(cola.listar("pendiente"))

    ids, barrera = [], threading.Barrier(2)

    def insertar():
        barrera.wait()
        for k in range(40):
            ids.append(cola.agregar_condicionado("encargo", "t", "ev", clave=f"k{k}"))

    v = threading.Thread(target=vigilar); v.start()
    hilos = [threading.Thread(target=insertar) for _ in range(2)]
    [h.start() for h in hilos]; [h.join() for h in hilos]
    parar.set(); v.join()
    assert not visto_pendiente                                    # nunca fue «pendiente»
    assert len(set(ids)) == 40 and len(cola.listar("esperando")) == 40
    assert not cola.paso()


def test_r02_reinicio_de_la_cola_conserva_el_encargo_esperando(tmp_path):
    a = ColaTrabajos(tmp_path / "c.db", lambda *x: "ok", lambda x: None)
    i = a.agregar_condicionado("encargo", "t", "ev", clave="k")
    b = ColaTrabajos(tmp_path / "c.db", lambda *x: "ok", lambda x: None)
    assert [t["id"] for t in b.listar("esperando")] == [i] and not b.paso()
    assert b.notificar("ev") == [i]
