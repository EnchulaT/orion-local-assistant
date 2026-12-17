import pytest

from core.validacion import Autorizaciones, ejecutar_validado, validar_argumentos, validar_llamada

ESQ = [
    {"type": "function", "function": {"name": "abrir_app", "parameters": {"type": "object", "properties": {
        "app": {"type": "string"}}, "required": ["app"]}}},
    {"type": "function", "function": {"name": "set_timer", "parameters": {"type": "object", "properties": {
        "segundos": {"type": "integer"}, "modo": {"type": "string", "enum": ["corto", "largo"]}},
        "required": ["segundos"]}}},
    {"type": "function", "function": {"name": "system_shutdown", "parameters": {"type": "object", "properties": {}}}},
]
ALIAS = {"open_app": "abrir_app", "timer": "set_timer"}
canon = lambda n: ALIAS.get((n or "").lower().strip(), (n or "").lower().strip())


def test_f07_nombres_inventados_se_rechazan_sin_ejecutar_nada():
    gastados = []
    v, r = ejecutar_validado("hackear_nasa", {"x": 1}, ESQ, lambda n, a: gastados.append(n), canon)
    assert not v.ok and v.motivo == "herramienta_inexistente" and r is None and gastados == []
    assert validar_llamada("", {}, ESQ, canon).motivo == "herramienta_inexistente"
    assert validar_llamada(None, {}, ESQ, canon).motivo == "herramienta_inexistente"


def test_f07_alias_se_resuelve_y_args_correctos_pasan():
    v = validar_llamada("open_app", {"app": "Spotify"}, ESQ, canon)
    assert v.ok and v.nombre == "abrir_app"


@pytest.mark.parametrize("args, texto", [
    ({}, "falta el argumento requerido: app"), ({"app": 5}, "app debe ser string"),
    ({"app": "x", "extra": 1}, "argumento no admitido: extra"),
])
def test_f07_argumentos_invalidos(args, texto):
    v = validar_llamada("abrir_app", args, ESQ, canon)
    assert not v.ok and v.motivo == "argumentos" and texto in v.detalle


def test_f07_tipos_y_enumeraciones():
    assert validar_argumentos(ESQ[1]["function"], {"segundos": 5, "modo": "corto"}) == ""
    assert "debe ser integer" in validar_argumentos(ESQ[1]["function"], {"segundos": True})
    assert "debe ser uno de" in validar_argumentos(ESQ[1]["function"], {"segundos": 5, "modo": "eterno"})
    assert validar_llamada("set_timer", "no es dict", ESQ, canon).motivo == "argumentos"


def test_f07_accion_con_permiso_exige_concesion_vigente_y_se_consume():
    t = [0.0]
    aut = Autorizaciones(reloj=lambda: t[0])
    hechos = []
    ejecutar = lambda n, a: hechos.append(n) or "apagado"
    v, _ = ejecutar_validado("system_shutdown", {}, ESQ, ejecutar, canon, aut)
    assert v.motivo == "sin_permiso" and hechos == []
    aut.conceder("system_shutdown", ttl_s=30)
    t[0] = 31                                                       # el permiso venció
    v, _ = ejecutar_validado("system_shutdown", {}, ESQ, ejecutar, canon, aut)
    assert v.motivo == "permiso_vencido" and hechos == []
    aut.conceder("system_shutdown", ttl_s=30)
    v, r = ejecutar_validado("system_shutdown", {}, ESQ, ejecutar, canon, aut)
    assert v.ok and r == "apagado" and hechos == ["system_shutdown"]
    v, _ = ejecutar_validado("system_shutdown", {}, ESQ, ejecutar, canon, aut)   # de un solo uso
    assert not v.ok and hechos == ["system_shutdown"]


def test_f07_revocar_y_acciones_normales_no_piden_permiso():
    aut = Autorizaciones()
    aut.conceder("system_shutdown")
    aut.revocar("system_shutdown")
    assert aut.estado("system_shutdown") == "ninguna"
    assert validar_llamada("abrir_app", {"app": "x"}, ESQ, canon, aut).ok


def test_f07_contra_el_catalogo_real_no_se_inventan_capacidades():
    import tools
    from benchmarks.corpus_herramientas import esquemas_registro
    esq = esquemas_registro()
    assert validar_llamada("abrir_app", {"app": "Discord"}, esq, tools.registry.nombre_canonico).ok
    assert validar_llamada("formatear_disco", {}, esq, tools.registry.nombre_canonico).motivo == "herramienta_inexistente"
    assert validar_llamada("system_shutdown", {}, esq, tools.registry.nombre_canonico).motivo == "sin_permiso"
