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
