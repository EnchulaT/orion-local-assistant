import pytest

from core.sincronizacion import Cliente, Servidor


@pytest.fixture
def srv(tmp_path):
    ejecutados = []
    s = Servidor(tmp_path / "s.db", al_crear=ejecutados.append)
    s.ejecutados = ejecutados
    return s


def red(srv, caidas=0, perder_respuesta=0):
    """Transporte simulado. `caidas`: envíos que fallan ANTES de llegar. `perder_respuesta`: llegan, pero la respuesta se pierde."""
    estado = {"caidas": caidas, "perder": perder_respuesta}

    def enviar(ops):
        if estado["caidas"]:
            estado["caidas"] -= 1
            raise ConnectionError("sin red")
        r = srv.aplicar(ops)
        if estado["perder"]:
            estado["perder"] -= 1
            raise ConnectionError("se perdió la respuesta")
        return r
    return enviar, srv.cambios_desde


def test_j18_crear_sin_red_y_sincronizar_despues_sin_duplicar(srv):
    c = Cliente()
    ident = c.crear("encargo", {"texto": "revisa el disco"})
    enviar, traer = red(srv, caidas=2)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            c.sincronizar(enviar, traer)
    assert len(c.cola) == 1 and srv.obtener(ident) is None            # la cola sobrevive a la desconexión
    assert c.sincronizar(enviar, traer) == 1 and c.cola == []
    assert srv.obtener(ident)["datos"]["texto"] == "revisa el disco" and c.copia[ident]["version"] == 1
    assert len(srv.ejecutados) == 1                                    # el efecto se disparó una vez


def test_j18_respuesta_perdida_y_reenvio_no_duplica_ni_repite_el_efecto(srv):
    c = Cliente()
    ident = c.crear("encargo", {"texto": "x"})
    enviar, traer = red(srv, perder_respuesta=1)
    with pytest.raises(ConnectionError):
        c.sincronizar(enviar, traer)                                   # el servidor SÍ lo aplicó
    assert srv.obtener(ident) is not None and len(c.cola) == 1
    c.sincronizar(enviar, traer)                                       # mismo op_id
    assert len(srv.cambios_desde(0)) == 1 and len(srv.ejecutados) == 1 and c.cola == []


def test_j18_dos_dispositivos_conflicto_gana_el_servidor_y_queda_para_revisar(srv):
    a, b = Cliente(), Cliente()
    ident = a.crear("pendiente", {"texto": "comprar pan", "hecho": False})
    env, traer = red(srv)
    a.sincronizar(env, traer)
    b.sincronizar(env, traer)
    assert b.copia[ident]["version"] == 1
    a.cambiar(ident, {"texto": "comprar pan integral"})
    b.cambiar(ident, {"hecho": True})                                  # ambos parten de la versión 1
    a.sincronizar(env, traer)
    b.sincronizar(env, traer)
    final = srv.obtener(ident)
    assert final["datos"] == {"texto": "comprar pan integral", "hecho": False} and final["version"] == 2
    assert len(b.conflictos) == 1 and b.conflictos[0]["operacion"]["datos"] == {"hecho": True}
    assert b.copia[ident]["datos"]["texto"] == "comprar pan integral"   # b ve la versión del servidor
    b.cambiar(ident, {"hecho": True})                                   # el usuario lo rehace sobre la versión nueva
    b.sincronizar(env, traer)
    assert srv.obtener(ident)["datos"] == {"texto": "comprar pan integral", "hecho": True} and srv.obtener(ident)["version"] == 3


def test_j18_un_segundo_dispositivo_recibe_lo_que_no_tenia_y_los_borrados(srv):
    a, b = Cliente(), Cliente()
    uno, dos = a.crear("pendiente", {"t": 1}), a.crear("encargo", {"t": 2})
    env, traer = red(srv)
    a.sincronizar(env, traer)
    b.sincronizar(env, traer)
    assert set(b.copia) == {uno, dos}
    a.borrar(uno)
    a.sincronizar(env, traer)
    b.sincronizar(env, traer)
    assert b.copia[uno]["borrado"] and not b.copia[dos]["borrado"]
    assert b.ultimo_seq == srv.cambios_desde(0)[-1]["seq"]


def test_j18_mismo_id_con_otra_operacion_y_ops_invalidas_no_duplican(srv):
    ops = [{"op_id": "1", "accion": "crear", "id": "X", "tipo": "encargo", "datos": {}},
           {"op_id": "2", "accion": "crear", "id": "X", "tipo": "encargo", "datos": {"otro": 1}},
           {"op_id": "3", "accion": "crear", "id": "Y", "tipo": "peligroso", "datos": {}},
           {"op_id": "4", "accion": "cambiar", "id": "NO", "base": 1, "datos": {}},
           {"op_id": "5", "accion": "explotar", "id": "X", "base": 1}]
    r = srv.aplicar(ops)
    assert [x["estado"] for x in r] == ["ok", "ok", "error", "no_existe", "error"] and r[1].get("ya_existia")
    assert len(srv.cambios_desde(0)) == 1 and len(srv.ejecutados) == 1
    assert srv.obtener("X")["datos"] == {}                              # la segunda no pisó la primera
    assert srv.aplicar([ops[0]])[0]["repetida"] is True and len(srv.ejecutados) == 1


def test_j18_desconexion_a_mitad_de_la_cola_conserva_lo_pendiente(srv):
    c = Cliente()
    ids = [c.crear("pendiente", {"n": i}) for i in range(3)]
    enviar, traer = red(srv)
    llamadas = []
    def corta(ops):
        llamadas.append(len(ops))
        if len(llamadas) == 1:
            return enviar(ops[:2])                                     # solo contesta 2 de 3
        return enviar(ops)
    assert c.sincronizar(corta, traer) == 2 and len(c.cola) == 1
    assert c.sincronizar(corta, traer) == 1 and c.cola == []
    assert {i["id"] for i in srv.cambios_desde(0)} == set(ids) and len(srv.ejecutados) == 3
