"""D08: el mismo contrato contra el almacén JSON y el SQLite."""
import datetime as dt
import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from core import agenda_sqlite
from core.agenda_sqlite import AlmacenSQLite, abrir_almacen, exportar_json, importar_json
from core.recordatorios import Almacen, interpretar
from tools.recordatorios import Vigilante

AHORA = dt.datetime(2026, 12, 16, 10, 0)


@pytest.fixture(params=[(Almacen, "a.json"), (AlmacenSQLite, "a.db")], ids=["json", "sqlite"])
def abrir(request, tmp_path):
    clase, nombre = request.param
    return lambda: clase(str(tmp_path / nombre))


def nuevo(almacen, texto):
    return almacen.agregar(interpretar(texto, AHORA), AHORA, literal=texto)


def test_identificadores_campos_y_orden_persisten(abrir):
    a = abrir()
    uno, dos = nuevo(a, "llamar a Juan mañana a las 3"), nuevo(a, "comprar pilas")
    assert uno.id != dos.id
    assert abrir().activos() == [uno, dos]
    assert uno.cuando == "2026-12-17T15:00" and uno.literal and not uno.avisado and not uno.hecho


def test_estados_persisten_y_lo_hecho_sale_de_activos(abrir):
    a = abrir()
    uno, dos = nuevo(a, "llamar a Juan"), nuevo(a, "comprar pilas")
    a.marcar(uno.id, avisado=True, cuando=dt.datetime(2026, 12, 18, 9, 0))
    a.marcar(dos.id, hecho=True)
    a.marcar("no-existe", hecho=True)
    (queda,) = abrir().activos()
    assert queda.id == uno.id and queda.avisado and queda.cuando.startswith("2026-12-18")


def test_resumir_no_pisa_un_cambio_ni_revive_lo_hecho(abrir):
    a = abrir()
    r = nuevo(a, "comprar pilas")
    assert not a.resumir(r.id, "otro texto", "Comprar baterías")
    assert a.resumir(r.id, r.texto, "Comprar baterías")
    assert abrir().activos()[0].original == r.texto
    a.marcar(r.id, hecho=True)
    assert not a.resumir(r.id, "Comprar baterías", "Otra cosa")
    assert abrir().activos() == []


def test_buscar_y_resumen_del_dia(abrir):
    a = abrir()
    r = nuevo(a, "reentrenar a Vimo")
    assert a.buscar("entrenar a Bimo").id == r.id and a.buscar("pagar arriendo") is None
    assert not a.resumen_hecho_hoy(AHORA.date())
    a.marcar_resumen(AHORA.date())
    assert abrir().resumen_hecho_hoy(AHORA.date())


def test_escrituras_de_dos_instancias_en_paralelo_no_se_pierden(tmp_path):
    ruta = str(tmp_path / "a.db")
    hilos = [threading.Thread(target=lambda i=i: nuevo(AlmacenSQLite(ruta), f"tarea {i}")) for i in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(AlmacenSQLite(ruta).activos()) == 20


def test_un_fallo_a_mitad_no_deja_cambios(tmp_path):
    a = AlmacenSQLite(str(tmp_path / "a.db"))
    r = nuevo(a, "comprar pilas")
    with pytest.raises(TypeError):
        a.marcar(r.id, hecho={1: {object(): 1}})   # no serializable
    assert a.activos() == [r]


def test_un_esquema_mas_nuevo_o_un_archivo_roto_no_se_tocan(tmp_path):
    ruta = tmp_path / "a.db"
    con = sqlite3.connect(ruta)
    con.execute("PRAGMA user_version=99")
    con.close()
    with pytest.raises(RuntimeError, match="99"):
        AlmacenSQLite(str(ruta))
    roto = tmp_path / "roto.db"
    roto.write_text("esto no es sqlite" * 50)
    with pytest.raises(sqlite3.DatabaseError):
        AlmacenSQLite(str(roto))
    assert roto.read_text().startswith("esto no es sqlite")


def _json_de_prueba(tmp_path):
    origen = Almacen(str(tmp_path / "recordatorios.json"))
    uno, dos = nuevo(origen, "llamar a Juan mañana a las 3"), nuevo(origen, "comprar pilas")
    origen.marcar(dos.id, hecho=True, original="pilas", campo_raro=[1, "ñ"])
    origen.marcar_resumen(AHORA.date())
    return tmp_path / "recordatorios.json"


def _todos(ruta_db):
    return AlmacenSQLite(str(ruta_db))._filas()


def test_importa_todo_igual_sin_tocar_el_json_y_repetir_no_duplica(tmp_path):
    origen = _json_de_prueba(tmp_path)
    antes = origen.read_bytes()
    a = abrir_almacen(str(tmp_path / "recordatorios.db"))
    assert _todos(a.ruta) == json.loads(antes)["recordatorios"]
    assert a.resumen_hecho_hoy(AHORA.date())
    assert importar_json(str(origen), a) == {"total": 2, "nuevos": 0, "ya_estaban": 2}
    assert len(_todos(a.ruta)) == 2 and origen.read_bytes() == antes


def test_lo_cambiado_despues_no_lo_pisa_una_segunda_importacion(tmp_path):
    origen = _json_de_prueba(tmp_path)
    a = abrir_almacen(str(tmp_path / "recordatorios.db"))
    (activo,) = a.activos()
    a.marcar(activo.id, hecho=True)
    importar_json(str(origen), a)
    assert abrir_almacen(a.ruta).activos() == []


def test_una_importacion_interrumpida_no_deja_nada_y_se_reintenta(tmp_path, monkeypatch):
    _json_de_prueba(tmp_path)
    ruta = str(tmp_path / "recordatorios.db")
    real, llamadas = agenda_sqlite._texto, []

    def se_corta(datos):
        llamadas.append(1)
        if len(llamadas) == 2:
            raise KeyboardInterrupt
        return real(datos)
    monkeypatch.setattr(agenda_sqlite, "_texto", se_corta)
    with pytest.raises(KeyboardInterrupt):
        abrir_almacen(ruta)
    assert _todos(ruta) == []
    monkeypatch.setattr(agenda_sqlite, "_texto", real)
    abrir_almacen(ruta)
    assert len(_todos(ruta)) == 2


def test_un_json_roto_no_se_da_por_importado(tmp_path):
    (tmp_path / "recordatorios.json").write_text("{roto")
    ruta = str(tmp_path / "recordatorios.db")
    with pytest.raises(ValueError):
        abrir_almacen(ruta)
    (tmp_path / "recordatorios.json").write_text('{"recordatorios": [], "ultimo_resumen": null}')
    assert abrir_almacen(ruta).activos() == []


def test_volver_a_json_conserva_lo_escrito_despues_y_no_pisa_archivos(tmp_path):
    _json_de_prueba(tmp_path)
    a = abrir_almacen(str(tmp_path / "recordatorios.db"))
    nuevo(a, "regar las plantas")
    destino = tmp_path / "vuelta.json"
    exportar_json(a, str(destino))
    assert [r.texto for r in Almacen(str(destino)).activos()] == [r.texto for r in a.activos()]
    assert Almacen(str(destino)).resumen_hecho_hoy(AHORA.date())
    with pytest.raises(FileExistsError):
        exportar_json(a, str(tmp_path / "recordatorios.json"))


def test_una_ruta_json_sigue_usando_el_almacen_json(tmp_path):
    assert type(abrir_almacen(str(tmp_path / "x.json"))) is Almacen


def test_los_historicos_se_ven_sin_reactivarse_y_se_restaura_solo_el_elegido(abrir):
    a = abrir()
    uno = nuevo(a, "llamar a Juan mañana a las 3")
    dos, tres = nuevo(a, "comprar pilas"), nuevo(a, "regar las plantas")
    a.marcar(uno.id, hecho=True)
    a.marcar(dos.id, hecho=True)
    assert [r.id for r in a.historicos()] == [uno.id, dos.id] and [r.id for r in a.activos()] == [tres.id]
    assert a.restaurar(uno.id) and not a.restaurar(tres.id) and not a.restaurar("no-existe")
    b = abrir()
    assert [r.id for r in b.historicos()] == [dos.id]
    restaurado = next(r for r in b.activos() if r.id == uno.id)
    assert restaurado.avisado and restaurado.cuando == uno.cuando


def test_un_restaurado_no_se_anuncia_solo(abrir):
    a = abrir()
    r = nuevo(a, "llamar a Juan mañana a las 3")
    a.marcar(r.id, hecho=True)
    a.restaurar(r.id)
    dichos = []
    presencia = SimpleNamespace(actualizar=lambda: None, presente=lambda: True, ventana=("", ""))
    Vigilante(a, dichos.append, presencia, resumen_del_dia=False,
              reloj=lambda: AHORA + dt.timedelta(days=9)).revisar()
    assert dichos == []


def test_cada_modificacion_queda_registrada_con_motivo(tmp_path):
    a = AlmacenSQLite(str(tmp_path / "a.db"))
    r = nuevo(a, "comprar pilas")
    a.resumir(r.id, r.texto, "Comprar baterías")
    a.marcar(r.id, motivo="completado por voz", hecho=True)
    a.marcar(r.id, hecho=True)                     # nada cambia: no se anota
    a.restaurar(r.id)
    h = a.historial(r.id)
    assert [c["motivo"] for c in h] == ["creado", "resumido", "completado por voz", "restaurado"]
    assert h[0]["antes"] is None and h[2]["antes"]["hecho"] is False and h[2]["despues"]["hecho"] is True
    assert "motivo" not in a.activos()[0]


def test_la_importacion_queda_en_el_historial_una_sola_vez(tmp_path):
    origen = _json_de_prueba(tmp_path)
    a = abrir_almacen(str(tmp_path / "recordatorios.db"))
    importar_json(str(origen), a)
    assert [c["motivo"] for r in a._filas() for c in a.historial(r["id"])] == ["importado", "importado"]


def test_si_no_se_puede_anotar_no_cambia_y_si_no_cambia_no_se_anota(tmp_path):
    a = AlmacenSQLite(str(tmp_path / "a.db"))
    r = nuevo(a, "comprar pilas")
    con = sqlite3.connect(a.ruta)
    con.execute("CREATE TRIGGER falla BEFORE INSERT ON cambios BEGIN SELECT RAISE(ABORT, 'sin disco'); END")
    con.commit()
    with pytest.raises(sqlite3.IntegrityError):
        a.marcar(r.id, hecho=True)
    assert a.activos() == [r]
    con.execute("DROP TRIGGER falla")
    con.execute("CREATE TRIGGER falla BEFORE UPDATE ON recordatorios BEGIN SELECT RAISE(ABORT, 'x'); END")
    con.commit()
    con.close()
    with pytest.raises(sqlite3.IntegrityError):
        a.marcar(r.id, hecho=True)
    assert [c["motivo"] for c in a.historial(r.id)] == ["creado"]
