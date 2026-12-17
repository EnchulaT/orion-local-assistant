"""Auditoría 2 (P1): una descarga que termina, se cancela o se sustituye mientras Orión está cerrado no deja el
encargo `esperando` para siempre. Archivos y colas reales; el «reinicio» crea monitor y centro nuevos."""
from types import SimpleNamespace

import pytest

from core.centro_avisos import CentroAvisos
from core.descargas import MonitorDescargas, publicar_en_cola
from core.trabajos import ColaTrabajos
import tools.encargar as enc


def arrancar(tmp_path, carpeta):
    """Un «arranque» de Orión: cola (misma base en disco), monitor y centro nuevos, sin memoria del anterior."""
    dicho, hechos = [], []
    cola = ColaTrabajos(tmp_path / "c.db", lambda tipo, texto, datos: hechos.append(texto) or "ok", lambda x: None)
    mon = MonitorDescargas(carpetas=[str(carpeta)], estancada_s=3600, esperados=cola.eventos_esperando)
    centro = CentroAvisos([mon], dicho.append,
                          suscriptores=[lambda o, inc: publicar_en_cola(cola, inc) if o == "descargas" else None])
    ctx = SimpleNamespace(trabajos=cola, centro_avisos=centro, config={"encargar_activo": True})
    return SimpleNamespace(cola=cola, mon=mon, centro=centro, ctx=ctx, dicho=dicho, hechos=hechos)


@pytest.fixture
def carpeta(tmp_path):
    c = tmp_path / "Descargas"
    c.mkdir()
    return c


def pedir(e, texto="avísame cuando termine la descarga"):
    return enc.handle_encargar({"tarea": texto}, e.ctx)


def test_termina_con_orion_cerrado_y_se_libera_al_volver(tmp_path, carpeta):
    (carpeta / "iso.img.part").write_bytes(b"x" * 10)
    e1 = arrancar(tmp_path, carpeta)
    assert pedir(e1).startswith("SAY::Listo")
    del e1                                              # Orión se cierra
    (carpeta / "iso.img.part").unlink()
    (carpeta / "iso.img").write_bytes(b"x" * 100)       # la descarga termina mientras está cerrado
    e2 = arrancar(tmp_path, carpeta)
    e2.centro.revisar()
    assert e2.cola.listar("esperando") == []
    assert e2.cola.paso() and len(e2.hechos) == 1 and "iso.img" in e2.hechos[0]
    e2.centro.revisar(); e2.centro.revisar()
    assert not e2.cola.paso()                           # una sola vez


def test_se_cancela_con_orion_cerrado(tmp_path, carpeta):
    (carpeta / "a.bin.part").write_bytes(b"x")
    e1 = arrancar(tmp_path, carpeta); pedir(e1)
    (carpeta / "a.bin.part").unlink()
    e2 = arrancar(tmp_path, carpeta); e2.centro.revisar()
    assert e2.cola.listar("esperando") == [] and e2.cola.listar("cancelado") and not e2.cola.paso()


def test_la_descarga_sigue_en_curso_tras_reiniciar_no_se_toca(tmp_path, carpeta):
    (carpeta / "a.bin.part").write_bytes(b"x")
    e1 = arrancar(tmp_path, carpeta); pedir(e1)
    e2 = arrancar(tmp_path, carpeta); e2.centro.revisar(); e2.centro.revisar()
    assert len(e2.cola.listar("esperando")) == 1 and not e2.cola.paso()


def test_archivo_sustituido_con_orion_cerrado_el_original_ya_no_espera(tmp_path, carpeta):
    (carpeta / "a.bin.part").write_bytes(b"x" * 5)
    e1 = arrancar(tmp_path, carpeta); pedir(e1)
    (carpeta / "a.bin.part").unlink()
    (carpeta / "a.bin.part").write_bytes(b"y" * 7)      # otra descarga del mismo nombre (otro inodo)
    (carpeta / "relleno").write_bytes(b"")              # (evita que el sistema reutilice el inodo liberado)
    e2 = arrancar(tmp_path, carpeta)
    if e2.mon.en_curso()[0]["id"] == e1.mon.en_curso()[0]["id"]:
        pytest.skip("el sistema de archivos reutilizó el inodo")
    e2.centro.revisar()
    assert e2.cola.listar("esperando") == [] and e2.cola.listar("cancelado")      # sin archivo final: se canceló


def test_dos_descargas_del_mismo_nombre_una_tras_otra_se_resuelven_por_separado(tmp_path, carpeta):
    (carpeta / "a.zip.part").write_bytes(b"1")
    e = arrancar(tmp_path, carpeta); pedir(e)
    primera = e.mon.en_curso()[0]["id"]
    (carpeta / "a.zip.part").unlink(); (carpeta / "a.zip").write_bytes(b"final")
    e.centro.revisar()
    assert e.cola.paso() and len(e.hechos) == 1
    (carpeta / "a.zip").unlink()
    (carpeta / "a.zip.part").write_bytes(b"22")         # la segunda, mismo nombre
    pedir(e)
    segunda = e.mon.en_curso()[0]["id"]
    if segunda == primera:
        pytest.skip("inodo reutilizado")
    assert len(e.cola.listar("esperando")) == 1
    (carpeta / "a.zip.part").unlink(); (carpeta / "a.zip").write_bytes(b"final2")
    e.centro.revisar()
    assert e.cola.paso() and len(e.hechos) == 2


def test_carpeta_ilegible_no_cancela_nada(tmp_path):
    ausente = tmp_path / "montaje"                      # p. ej. un disco desmontado: no es una cancelación
    e1 = arrancar(tmp_path, tmp_path)
    e1.cola.agregar_condicionado("encargo", "avisar", f"descarga_termino:{ausente}/x.zip.part#99", clave="k")
    e1.centro.revisar()
    assert len(e1.cola.listar("esperando")) == 1


def test_reinicio_durante_la_transicion_no_duplica(tmp_path, carpeta):
    (carpeta / "a.bin.part").write_bytes(b"x")
    e1 = arrancar(tmp_path, carpeta); pedir(e1)
    (carpeta / "a.bin.part").unlink(); (carpeta / "a.bin").write_bytes(b"ok")
    e1.centro.revisar()                                  # se publicó pero Orión se cae antes de ejecutar el encargo
    e2 = arrancar(tmp_path, carpeta); e2.centro.revisar(); e2.centro.revisar()
    assert e2.cola.paso() and not e2.cola.paso() and len(e2.hechos) == 1
