"""Cola durable, reinicio, RAM y notas verificadas, sin inferencia ni agenda real."""
import json
import threading
from types import SimpleNamespace

import pytest

from core.recordatorios import Almacen, interpretar
from core.trabajos import ColaTrabajos, Procesador, nota_estructurada
from tools import recordatorios


def test_recupera_encargo_sin_duplicar(tmp_path):
    ruta = tmp_path / "cola.db"
    avisos, procesados = [], []
    ocupado = threading.Event()
    ocupado.set()
    listo = threading.Event()
    def procesar(tipo, texto, datos):
        procesados.append((tipo, texto, datos))
        return "6 gigas disponibles."
    def avisar(texto):
        avisos.append(texto)
        listo.set()
    primera = ColaTrabajos(ruta, procesar, avisar, ocupado.is_set)
    ident = primera.agregar("encargo", "ver memoria", clave="prueba")
    assert primera.agregar("encargo", "ver memoria", clave="prueba") == ident
    assert not primera.paso()
    primera._tomar()  # simular proceso interrumpido
    segunda = ColaTrabajos(ruta, procesar, avisar).iniciar()
    try:
        assert listo.wait(5)
        with pytest.raises(BlockingIOError):
            ColaTrabajos(ruta, procesar, avisar).iniciar()
    finally:
        segunda.parar()
    assert procesados == [("encargo", "ver memoria", {})]
    assert len(avisos) == 1
    assert segunda.recientes()[0]["estado"] == "hecho"
    assert not segunda.paso()


def test_reintento_conserva_literal_y_falla_sin_fingir_exito(tmp_path):
    avisos = []
    def fallo(*args):
        raise RuntimeError("detalle privado")
    cola = ColaTrabajos(tmp_path / "c.db", fallo, avisos.append)
    cola.agregar("encargo", "frase original")
    assert cola.paso() and cola.recientes()[0]["estado"] == "pendiente"
    assert cola.paso() and not cola.paso()
    fila = cola.recientes()[0]
    assert fila["intentos"] == 2 and fila["estado"] == "falló" and fila["texto"] == "frase original"
    assert len(avisos) == 1 and "detalle privado" not in str(fila)


def test_nota_estructurada():
    def chat(**kwargs):
        assert kwargs["esquema"]["additionalProperties"] is False
        return {"message": {"content": json.dumps({"que": "comprar leche", "cuando": "viernes", "repetir": ""})}}
    assert nota_estructurada(SimpleNamespace(chat=chat), "viernes", "por ahí que tienes que comprar leche",
                            "viernes") == "comprar leche"


@pytest.mark.parametrize("mal", ["comprar pan", "comprar leche", "leche", "", "comprar 3 litros", "no comprar"])
def test_no_perder_negacion_ni_inventar(mal):
    srv = SimpleNamespace(chat=lambda **kw: {"message": {"content": json.dumps(
        {"que": mal, "cuando": "", "repetir": ""})}})
    with pytest.raises(ValueError):
        nota_estructurada(srv, "mañana", "no comprar leche")


def test_el_modelo_no_cambia_fecha_ni_repeticion():
    def chat(**kwargs):
        campos = kwargs["esquema"]["properties"]
        assert campos["que"]["enum"] == ["no comprar leche", "tengo que no comprar leche"]
        assert campos["cuando"]["enum"] == ["2026-12-16T10:30"]
        return {"message": {"content": json.dumps(
            {"que": "no comprar leche", "cuando": "otra hora", "repetir": "diario"})}}
    with pytest.raises(ValueError):
        nota_estructurada(SimpleNamespace(chat=chat), "mañana", "tengo que no comprar leche",
                          "2026-12-16T10:30")


def test_guardado_antes_de_modelo_y_sin_ediciones_tardias(tmp_path, monkeypatch):
    almacen = Almacen(str(tmp_path / "agenda.json"))
    monkeypatch.setitem(recordatorios._estado, "almacen", almacen)
    cola = ColaTrabajos(tmp_path / "c.db", Procesador({}, almacen), print)
    ctx = SimpleNamespace(config={"recordatorios_sintetizar": True}, trabajos=cola)
    frase = "Recuérdame en dos minutos que tengo que comprar leche"
    respuesta = recordatorios.handle_crear({"texto": frase}, ctx)
    assert "Listo" in respuesta
    r = almacen.activos()[0]
    assert r.literal == frase and r.cuando and cola.recientes()[0]["estado"] == "pendiente"
    almacen.marcar(r.id, hecho=True)
    assert not almacen.resumir(r.id, r.texto, "comprar leche")
    assert not almacen.activos()


def test_conserva_fecha_original(tmp_path):
    almacen = Almacen(str(tmp_path / "r.json"))
    r = almacen.agregar(interpretar("recuérdame mañana que tengo que comprar leche"))
    assert almacen.resumir(r.id, r.texto, "comprar leche")
    nuevo = Almacen(almacen.ruta).activos()[0]
    assert nuevo.cuando == r.cuando and nuevo.original == r.texto and nuevo.texto == "comprar leche"


def test_limite_antes_de_cargar_modelo(tmp_path):
    cfg = {"encargar_modelo": __file__, "llm_backend": "llamacpp", "ram_limite_mib": 1, "encargar_activo": True}
    with pytest.raises(MemoryError):
        Procesador(cfg, None)("encargo", "disco", {})


def test_memoria_idempotente(tmp_path):
    from core import memoria_larga
    ruta = tmp_path / "memoria.db"
    procesar = Procesador({"memoria_archivo": ruta}, None)
    for _ in range(2):
        procesar("memoria", "me gusta la salsa", {"dato":"me gusta la salsa"})
    assert memoria_larga.listar(ruta) == ["me gusta la salsa"]
