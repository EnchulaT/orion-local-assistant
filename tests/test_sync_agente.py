"""J18 en el agente: lo creado en el celular llega una vez a la agenda o a la cola de trabajos."""
import datetime as dt
import types

import tools
from tests.test_agent import agent, bot  # noqa: F401


def test_pendiente_va_a_la_agenda_y_encargo_a_la_cola_una_sola_vez(agent, tmp_path, monkeypatch):  # noqa: F811
    from core.agenda_sqlite import AlmacenSQLite
    from core.sincronizacion import Servidor
    almacen = AlmacenSQLite(str(tmp_path / "a.db"))
    monkeypatch.setattr(tools.recordatorios, "_almacen", lambda ctx: almacen)
    cola = []
    b = bot(agent, trabajos=types.SimpleNamespace(agregar=lambda tipo, texto, **k: cola.append((tipo, texto))))
    sync = Servidor(str(tmp_path / "s.db"), b._crear_desde_celular)
    ops = [{"op_id": "1", "accion": "crear", "id": "a", "tipo": "pendiente", "datos": {"texto": "recuérdame pagar el agua mañana a las 3"}},
           {"op_id": "2", "accion": "crear", "id": "b", "tipo": "encargo", "datos": {"texto": "revisa el disco"}}]
    sync.aplicar(ops)
    sync.aplicar(ops)                                  # reenvío completo
    assert len(almacen.activos()) == 1 and "pagar el agua" in almacen.activos()[0].texto
    assert cola == [("encargo", "revisa el disco")]


def test_un_efecto_que_falla_no_rompe_la_sincronizacion(agent, tmp_path, monkeypatch):  # noqa: F811
    from core.sincronizacion import Servidor
    monkeypatch.setattr(tools.recordatorios, "_almacen", lambda ctx: (_ for _ in ()).throw(OSError("disco")))
    b = bot(agent, trabajos=None)
    r = Servidor(str(tmp_path / "s.db"), b._crear_desde_celular).aplicar(
        [{"op_id": "1", "accion": "crear", "id": "a", "tipo": "pendiente", "datos": {"texto": "algo"}}])
    assert r[0]["estado"] == "ok"
