import pytest

from core.planes import Paso, Plan, PlanInvalido, planear

FRASE = "Abre Spotify y YouTube, luego dime la hora y averigua qué programas están gastando más memoria"


@pytest.fixture(scope="module", autouse=True)
def herramientas():
    import tools
    tools.load_user_tools()


def test_f08_ejemplo_de_la_guia_da_cuatro_pasos_identificados():
    plan = planear(FRASE)
    assert [p.id for p in plan.pasos] == ["p1", "p2", "p3", "p4"] and not plan.sin_resolver
    assert [p.herramienta for p in plan.pasos] == ["abrir_spotify", "open_youtube", "get_time", "encargar"]
    assert plan.pasos[3].args["tarea"].lower().startswith("averigua qué programas")      # diagnóstico como encargo local
    assert all(p.estado == "pendiente" for p in plan.pasos)


def test_f08_dependencias_luego_ordena_los_grupos_y_el_mismo_grupo_es_independiente():
    plan = planear(FRASE)
    assert plan.pasos[0].depende_de == [] and plan.pasos[1].depende_de == []
    assert plan.pasos[2].depende_de == ["p1", "p2"] and plan.pasos[3].depende_de == ["p1", "p2"]
    assert [p.id for p in plan.orden()] == ["p1", "p2", "p3", "p4"]


def test_f08_pedazos_que_no_se_entienden_no_se_inventan():
    plan = planear("Abre Spotify, luego glorbo zanzibar")
    assert [p.herramienta for p in plan.pasos] == ["abrir_spotify"] and plan.sin_resolver == ["glorbo zanzibar"]
    assert planear("blablá").pasos == []


def test_f08_rechaza_ciclos_ids_repetidos_dependencias_y_estados_invalidos():
    a = Paso("a", "x", {}, "a", depende_de=["b"])
    b = Paso("b", "x", {}, "b", depende_de=["a"])
    with pytest.raises(PlanInvalido, match="ciclo"):
        Plan([a, b]).validar()
    with pytest.raises(PlanInvalido, match="no existe"):
        Plan([Paso("a", "x", {}, "a", depende_de=["z"])]).validar()
    with pytest.raises(PlanInvalido, match="mismo id"):
        Plan([Paso("a", "x", {}, "a"), Paso("a", "x", {}, "a")]).validar()
    with pytest.raises(PlanInvalido, match="estado"):
        Plan([Paso("a", "x", {}, "a", estado="raro")]).validar()
    with pytest.raises(PlanInvalido, match="sin pasos|no tiene"):
        Plan([]).validar()
    with pytest.raises(PlanInvalido, match="demasiados"):
        Plan([Paso(f"p{i}", "x", {}, "t") for i in range(9)]).validar()
    consigo = Paso("a", "x", {}, "a", depende_de=["a"])
    with pytest.raises(PlanInvalido):
        Plan([consigo]).validar()


def test_f08_resolver_inyectable_y_una_sola_peticion():
    plan = planear("pon música", resolver=lambda c: ("spotify_musica", {"consulta": "música"}))
    assert len(plan.pasos) == 1 and plan.pasos[0].herramienta == "spotify_musica"


from core.planes import ejecutar_plan
from core.validacion import Autorizaciones

ESQ = [{"type": "function", "function": {"name": n, "parameters": {"type": "object", "properties": {
    "tarea": {"type": "string"}}}}} for n in ("a", "b", "c", "d", "system_shutdown")]


def plan_lineal(*pasos):
    """pasos: (id, herramienta, [deps])"""
    return Plan([Paso(i, h, {}, i, depende_de=list(d)) for i, h, d in pasos]).validar()


def test_f09_orden_correcto_y_verificacion_antes_de_continuar():
    traza = []
    plan = plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]), ("p3", "c", ["p2"]))
    inf = ejecutar_plan(plan, lambda n, a: traza.append(n) or f"ok-{n}", ESQ)
    assert traza == ["a", "b", "c"] and inf.completo and inf.ejecutados == ["p1", "p2", "p3"]
    assert plan.por_id("p2").resultado == "ok-b"


def test_f09_un_fallo_bloquea_a_los_dependientes_pero_no_a_los_independientes():
    traza = []
    def ejecutar(n, a):
        traza.append(n)
        return "SEARCH_ERROR" if n == "b" else "ok"
    plan = plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]), ("p3", "c", ["p2"]), ("p4", "d", ["p1"]))
    inf = ejecutar_plan(plan, ejecutar, ESQ)
    assert inf.pasos == {"p1": "hecho", "p2": "fallo", "p3": "bloqueado", "p4": "hecho"}
    assert traza == ["a", "b", "d"] and "p2" in inf.motivos["p3"] and not inf.completo


def test_f09_excepcion_del_handler_no_tumba_el_plan():
    def ejecutar(n, a):
        if n == "a":
            raise RuntimeError("boom")
        return "ok"
    plan = plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]), ("p3", "c", []))
    inf = ejecutar_plan(plan, ejecutar, ESQ)
    assert inf.pasos == {"p1": "fallo", "p2": "bloqueado", "p3": "hecho"} and inf.motivos["p1"] == "RuntimeError"


def test_f09_revalida_herramienta_y_permisos_al_actuar_no_al_planear():
    t = [0.0]
    aut = Autorizaciones(reloj=lambda: t[0])
    aut.conceder("system_shutdown", ttl_s=10)
    hechos = []
    def ejecutar(n, a):
        hechos.append(n)
        t[0] += 20                                    # el paso 1 tarda y el permiso vence antes del paso 2
        return "ok"
    plan = plan_lineal(("p1", "a", []), ("p2", "system_shutdown", ["p1"]), ("p3", "inventada", []))
    inf = ejecutar_plan(plan, ejecutar, ESQ, autorizaciones=aut)
    assert hechos == ["a"] and inf.pasos["p2"] == "fallo" and "permiso_vencido" in inf.motivos["p2"]
    assert inf.pasos["p3"] == "fallo" and "herramienta_inexistente" in inf.motivos["p3"]


def test_f09_verificacion_personalizada_y_ya_hechos_no_se_repiten():
    hechos = []
    plan = plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]))
    inf = ejecutar_plan(plan, lambda n, a: hechos.append(n) or "no", ESQ, verificar=lambda p, r: r == "si")
    assert inf.pasos == {"p1": "fallo", "p2": "bloqueado"} and hechos == ["a"]
    plan2 = plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]))
    plan2.por_id("p1").estado = "hecho"
    hechos.clear()
    inf = ejecutar_plan(plan2, lambda n, a: hechos.append(n) or "ok", ESQ)
    assert hechos == ["b"] and inf.completo


from core.planes import resumir


def plan_cuatro():
    return plan_lineal(("p1", "a", []), ("p2", "b", []), ("p3", "c", ["p1", "p2"]), ("p4", "d", ["p3"]))


def test_f10_fallo_parcial_informa_que_falto_y_por_que():
    plan = plan_cuatro()
    inf = ejecutar_plan(plan, lambda n, a: "SEARCH_ERROR" if n == "b" else "ok", ESQ)
    r = resumir(plan, inf)
    assert [p.id for p in r.hechos] == ["p1"] and [p.id for p, _ in r.faltaron] == ["p2", "p3", "p4"]
    assert r.parcial and r.texto.startswith("Hice 1 de 4.") and "Faltó:" in r.texto
    motivos = dict((p.id, m) for p, m in r.faltaron)
    assert motivos["p2"] == "el resultado no pasó la verificación" and "depende de p2" in motivos["p3"]


def test_f10_contrasta_con_los_efectos_realmente_observados():
    plan = plan_cuatro()
    inf = ejecutar_plan(plan, lambda n, a: "ok", ESQ)                 # el handler dice «ok» en todos
    efectos = {"p1": True, "p2": False, "p3": True, "p4": True}      # pero el efecto del p2 nunca ocurrió
    r = resumir(plan, inf, observar=lambda p: efectos[p.id])
    assert [p.id for p in r.discrepancias] == ["p2"] and [p.id for p in r.hechos] == ["p1", "p3", "p4"]
    assert r.parcial and "no vi que se completara" in r.texto and "Hice 3 de 4" in r.texto
    assert "Listo" not in r.texto


def test_f10_todo_bien_nada_y_efectos_no_observables():
    plan = plan_cuatro()
    r = resumir(plan, ejecutar_plan(plan, lambda n, a: "ok", ESQ), observar=lambda p: None)
    assert r.texto == "Listo, hice todo lo que pediste." and not r.parcial
    plan = plan_cuatro()
    r = resumir(plan, ejecutar_plan(plan, lambda n, a: "SEARCH_ERROR", ESQ))
    assert r.texto == "No pude hacer nada de lo que pediste." and not r.parcial


from core.planes import EjecucionPlan


def test_f11_cancelar_entre_pasos_conserva_lo_hecho_y_no_ejecuta_mas():
    hechos = []
    plan = plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]), ("p3", "c", ["p2"]))
    ej = EjecucionPlan(plan, lambda n, a: hechos.append(n) or "ok", ESQ)
    assert ej.siguiente().id == "p1"
    ej.cancelar()
    assert ej.siguiente() is None
    assert hechos == ["a"] and [p.estado for p in plan.pasos] == ["hecho", "cancelado", "cancelado"]
    assert sum(ej.efectos.values()) == 1


def test_f11_corregir_pendientes_no_repite_los_efectos_ya_hechos():
    hechos = []
    ej = EjecucionPlan(plan_lineal(("p1", "a", []), ("p2", "b", ["p1"]), ("p3", "c", ["p2"])),
                       lambda n, a: hechos.append(n) or "ok", ESQ)
    ej.siguiente()                                                    # hizo «a»
    nuevo = plan_lineal(("p1", "a", []), ("p2", "d", ["p1"]))        # el usuario corrige: repite «a», cambia lo demás
    ej.corregir(nuevo)
    ej.correr()
    assert hechos == ["a", "d"]                                       # «a» una sola vez; b y c ya no corren
    assert all(v == 1 for v in ej.efectos.values())
    estados = {p.id: p.estado for p in ej.plan.pasos}
    assert estados["p1"] == "hecho" and estados["c1"] == "omitido" and estados["c2"] == "hecho"
    assert not any(p.herramienta in ("b", "c") and p.estado == "hecho" for p in ej.plan.pasos)


def test_f11_corregir_un_argumento_ejecuta_la_version_nueva_una_vez():
    hechos = []
    p1 = Paso("p1", "a", {"tarea": "viejo"}, "a")
    ej = EjecucionPlan(Plan([p1, Paso("p2", "b", {"tarea": "x"}, "b", depende_de=["p1"])]),
                       lambda n, a: hechos.append((n, a.get("tarea"))) or "ok", ESQ)
    ej.siguiente()
    ej.corregir(Plan([Paso("n1", "b", {"tarea": "corregido"}, "b")]))
    ej.correr()
    assert hechos == [("a", "viejo"), ("b", "corregido")]


def test_f11_corregir_un_plan_cancelado_se_rechaza_y_el_fallo_bloquea_al_resto():
    ej = EjecucionPlan(plan_lineal(("p1", "a", []), ("p2", "b", ["p1"])), lambda n, a: "SEARCH_ERROR", ESQ)
    assert ej.correr() == {"p1": "fallo", "p2": "bloqueado"}
    ej.cancelar()
    with pytest.raises(PlanInvalido):
        ej.corregir(plan_lineal(("x", "c", [])))
