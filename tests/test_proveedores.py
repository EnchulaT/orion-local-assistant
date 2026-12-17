import socket

import pytest

from core.proveedores import Funcion, Registro, SinProveedor


def reg(remotos=False):
    r = Registro(remotos_permitidos=remotos)
    return r


def test_j07_el_local_va_primero_aunque_el_remoto_se_registre_antes():
    r = reg(remotos=True)
    r.registrar(Funcion("llm", "nube", lambda **d: "nube", local=False))
    r.registrar(Funcion("llm", "bonsai", lambda **d: "local"))
    res = r.invocar("llm", texto="hola")
    assert (res.valor, res.proveedor, res.local, res.salio_de_la_maquina) == ("local", "bonsai", True, False)


def test_j07_indisponibilidad_local_cae_al_siguiente_local_y_deja_rastro():
    r = reg()
    r.registrar(Funcion("llm", "a", lambda **d: "A", disponible=lambda: False))
    r.registrar(Funcion("llm", "b", lambda **d: (_ for _ in ()).throw(RuntimeError("boom"))))
    r.registrar(Funcion("llm", "c", lambda **d: "C"))
    res = r.invocar("llm")
    assert res.valor == "C" and res.intentos == [("a", "no disponible"), ("b", "falló: RuntimeError"), ("c", "ok")]


def test_j07_sin_permiso_no_se_toca_la_red_ni_se_consulta_al_remoto(monkeypatch):
    llamadas = []
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: llamadas.append(a) or (_ for _ in ()).throw(AssertionError("red")))
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: llamadas.append(a) or (_ for _ in ()).throw(AssertionError("red")))
    tocado = []
    class Nube(Funcion):
        def disponible(self):
            tocado.append("disponible")
            return True
    r = reg(remotos=False)
    r.registrar(Funcion("llm", "local", lambda **d: 1, disponible=lambda: False))          # el local NO está disponible
    r.registrar(Nube("llm", "nube", lambda **d: tocado.append("invocar"), local=False))
    with pytest.raises(SinProveedor, match="local: no disponible"):
        r.invocar("llm")
    assert llamadas == [] and tocado == []                                                  # cero conexiones, remoto ni consultado


def test_j07_con_permiso_el_remoto_solo_entra_si_fallan_los_locales():
    r = reg(remotos=True)
    r.registrar(Funcion("busqueda", "ddg", lambda **d: "ddg", local=False))
    r.registrar(Funcion("busqueda", "indice", lambda **d: "x", disponible=lambda: False))
    res = r.invocar("busqueda", q="hola")
    assert res.proveedor == "ddg" and res.salio_de_la_maquina
    assert res.intentos == [("indice", "no disponible"), ("ddg", "ok")]


def test_j07_capacidades_separadas_registro_reemplaza_y_error_claro():
    r = reg()
    r.registrar(Funcion("llm", "x", lambda **d: 1))
    r.registrar(Funcion("llm", "x", lambda **d: 2))
    assert r.invocar("llm").valor == 2
    with pytest.raises(SinProveedor, match="ninguno registrado"):
        r.invocar("stt")
