import sqlite3

import pytest

from core import memoria_larga as ml
from core import memoria_tipos as mt

T0 = 1_800_000_000.0


@pytest.fixture
def db(tmp_path):
    return tmp_path / "m.db"


def test_j01_cada_tipo_tiene_propietario_caducidad_y_alcance():
    assert mt.TIPOS["personal"].ttl_s is None and mt.TIPOS["personal"].propietario == "usuario"
    assert mt.TIPOS["conversacional"].alcance == "sesion" and mt.TIPOS["conversacional"].ttl_s == 6 * 3600
    assert mt.TIPOS["episodica"].ttl_s == 90 * 86400
    assert mt.TIPOS["operativa"].propietario == "orion" and not mt.TIPOS["operativa"].en_prompt


def test_j01_aislamiento_entre_sesiones(db):
    mt.recordar_tipado("hablábamos del viaje a Cartagena", "conversacional", db, sesion="A", ahora=T0)
    mt.recordar_tipado("mi gata se llama Luna", "personal", db, ahora=T0)
    assert [t for t, _ in mt.listar_tipado(ruta=db, sesion="A", ahora=T0)] == ["hablábamos del viaje a Cartagena", "mi gata se llama Luna"]
    assert [t for t, _ in mt.listar_tipado(ruta=db, sesion="B", ahora=T0)] == ["mi gata se llama Luna"]
    assert ml.buscar("viaje Cartagena", 3, db, sesion="A", ahora=T0) == ["hablábamos del viaje a Cartagena"]
    assert ml.buscar("viaje Cartagena", 3, db, sesion="B", ahora=T0) == []
    assert ml.buscar("viaje Cartagena", 3, db, ahora=T0) == []                 # sin sesión: tampoco
    assert ml.buscar("gata Luna", 3, db, sesion="B", ahora=T0) == ["mi gata se llama Luna"]


def test_j01_caducidad_por_tipo_y_limpieza(db):
    mt.recordar_tipado("fui al médico el martes", "episodica", db, ahora=T0)
    mt.recordar_tipado("mi gata Luna", "personal", db, ahora=T0)
    mt.recordar_tipado("charla de hoy", "conversacional", db, sesion="A", ahora=T0)
    despues = T0 + 91 * 86400
    assert ml.buscar("médico martes", 3, db, ahora=T0 + 86400) == ["fui al médico el martes"]
    assert ml.buscar("médico martes", 3, db, ahora=despues) == []             # caducó (90 días)
    assert [t for t, _ in mt.listar_tipado(ruta=db, sesion="A", ahora=despues)] == ["mi gata Luna"]
    assert mt.limpiar_vencidos(db, ahora=despues) == 2
    assert ml.listar(db) == ["mi gata Luna"]


def test_j01_la_memoria_operativa_nunca_llega_al_prompt(db):
    mt.recordar_tipado("la cola tiene 3 encargos pendientes", "operativa", db, ahora=T0)
    assert ml.buscar("cola encargos pendientes", 3, db, ahora=T0) == []
    assert mt.listar_tipado("operativa", db, ahora=T0)[0][0].startswith("la cola")


def test_j01_validaciones_y_olvido_de_sesion(db):
    with pytest.raises(ValueError):
        mt.recordar_tipado("x", "inventada", db)
    with pytest.raises(ValueError):
        mt.recordar_tipado("x", "conversacional", db)                          # falta la sesión
    assert mt.recordar_tipado("  ", "personal", db) is False
    mt.recordar_tipado("tema uno", "conversacional", db, sesion="A", ahora=T0)
    mt.recordar_tipado("tema dos", "conversacional", db, sesion="B", ahora=T0)
    assert mt.olvidar_sesion("A", db) == 1
    assert [t for t, _ in mt.listar_tipado("conversacional", db, sesion="B", ahora=T0)] == ["tema dos"]


def test_j01_base_anterior_se_migra_como_personal_global(tmp_path):
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as con:
        con.execute("CREATE TABLE hechos (id INTEGER PRIMARY KEY, texto TEXT NOT NULL UNIQUE, "
                    "origen TEXT NOT NULL DEFAULT 'pedido', creado REAL NOT NULL)")
        con.execute("INSERT INTO hechos(texto, creado) VALUES ('mi cumpleaños es en mayo', 1.0)")
    assert ml.buscar("cumpleaños mayo", 3, ruta) == ["mi cumpleaños es en mayo"]
    assert mt.listar_tipado(ruta=ruta) == [("mi cumpleaños es en mayo", "personal")]


def test_j02_procedencia_fecha_y_vigencia(db):
    mt.recordar_tipado("fui al dentista", "episodica", db, ahora=T0, procedencia="voz")
    [r] = mt.detalle(db, ahora=T0)
    assert (r.procedencia, r.creado, r.estado, r.confianza) == ("voz", T0, "vigente", "alta")
    assert r.caduca == T0 + 90 * 86400


def test_j02_recuerdo_vencido_se_marca_y_se_puede_ocultar_o_renovar(db):
    mt.recordar_tipado("fui al dentista", "episodica", db, ahora=T0, procedencia="voz")
    despues = T0 + 100 * 86400
    assert mt.detalle(db, ahora=despues)[0].estado == "vencido"
    assert mt.detalle(db, ahora=despues, incluir_vencidos=False) == []
    assert mt.renovar("fui al dentista", db, ahora=despues) and mt.detalle(db, ahora=despues)[0].estado == "vigente"
    assert mt.renovar("no existe", db) is False


def test_j02_recuerdo_antiguo_sin_procedencia_queda_desconocido_y_de_confianza_baja(tmp_path):
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as con:
        con.execute("CREATE TABLE hechos (id INTEGER PRIMARY KEY, texto TEXT NOT NULL UNIQUE, "
                    "origen TEXT NOT NULL DEFAULT 'pedido', creado REAL NOT NULL)")
        con.execute("INSERT INTO hechos(texto, creado) VALUES ('vivo en Cali', 5.0)")
    [r] = mt.detalle(ruta, ahora=T0)
    assert (r.procedencia, r.confianza, r.estado, r.creado, r.tipo) == ("desconocida", "baja", "vigente", 5.0, "personal")
    assert ml.buscar("vivo Cali", 3, ruta) == ["vivo en Cali"]                 # sigue disponible


def test_j02_lo_que_guarda_el_agente_nace_con_procedencia(tmp_path):
    """Las rutas reales de escritura («recuerda que…» y la memoria automática) no dejan procedencia «desconocida»."""
    from core import memoria_larga as ml, memoria_tipos as mt
    ruta = str(tmp_path / "m.db")
    ml.recordar("me gusta el café sin azúcar", ruta, origen="pedido")
    ml.recordar("vivo en Cali", ruta, origen="auto")
    ml.recordar("dato con procedencia propia", ruta, origen="tablero", procedencia="corregido por tablero")
    por = {r.texto: r for r in mt.detalle(ruta)}
    assert por["me gusta el café sin azúcar"].procedencia == "dicho por el usuario (voz)"
    assert por["vivo en Cali"].procedencia.startswith("inferido") and por["vivo en Cali"].confianza == "alta"
    assert por["dato con procedencia propia"].procedencia == "corregido por tablero"
