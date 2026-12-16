"""E03: corpus conversacional etiquetado y con ajuste/evaluación sin solapamiento."""
import pytest

from benchmarks.corpus_charla import cargar_corpus, normalizar, por_particion, validar_corpus


def _dialogo(ident, particion, actual, previo=None, tema="animo", contexto="memoria"):
    return {
        "id": ident, "tema": tema, "contexto": contexto, "particion": particion,
        "historial": [
            {"rol": "usuario", "texto": previo or f"Contexto distinto del diálogo {ident}."},
            {"rol": "asistente", "texto": "Te entiendo."},
            {"rol": "usuario", "texto": actual},
        ],
        "hechos": ["Un dato del diálogo."],
        "criterios": ["Responder de forma coherente."],
        "evitar": ["Inventar datos."],
    }


def test_corpus_real_separa_particiones_y_cubre_temas():
    corpus = cargar_corpus()
    dialogos = corpus["dialogos"]
    assert corpus["meta"]["idioma"] == "es-CO"
    assert corpus["resumen"]["dialogos"] == 24
    assert corpus["resumen"]["por_particion"] == {"ajuste": 12, "evaluacion": 12}
    assert len(por_particion(dialogos, "ajuste")) == 12
    assert len(por_particion(dialogos, "evaluacion")) == 12
    assert corpus["resumen"]["por_tema"] == {
        "animo": 4, "ciudad": 4, "cocina": 4, "estudio": 4, "familia": 4, "musica": 4}
    assert corpus["resumen"]["por_contexto"] == {
        "consejo": 6, "correccion": 6, "limite": 6, "memoria": 6}
    for particion in ("ajuste", "evaluacion"):
        parte = por_particion(dialogos, particion)
        assert {d["tema"] for d in parte} == set(corpus["meta"]["temas"])
        assert {d["contexto"] for d in parte} == set(corpus["meta"]["contextos"])
    mensajes = {
        p: {normalizar(m["texto"]) for d in por_particion(dialogos, p)
            for m in d["historial"] if m["rol"] == "usuario"}
        for p in ("ajuste", "evaluacion")}
    assert mensajes["ajuste"].isdisjoint(mensajes["evaluacion"])


def test_validar_corpus_acepta_dos_dialogos_independientes():
    dialogos = [
        _dialogo("CA-X", "ajuste", "Necesito una idea para cenar hoy."),
        _dialogo("CE-X", "evaluacion", "¿Qué puedo cocinar con arroz y huevo?", tema="cocina",
                 contexto="consejo"),
    ]
    resumen = validar_corpus(dialogos)
    assert resumen["dialogos"] == 2 and resumen["mensajes_usuario"] == 4


def test_validar_rechaza_mensaje_repetido_entre_particiones():
    repetido = "¿Me recuerdas qué te dije ayer?"
    dialogos = [
        _dialogo("CA-X", "ajuste", repetido),
        _dialogo("CE-X", "evaluacion", repetido),
    ]
    with pytest.raises(ValueError, match="mensaje de usuario repetido"):
        validar_corpus(dialogos)


def test_validar_rechaza_roles_invalidos_y_falta_de_particion():
    malo = _dialogo("CA-X", "ajuste", "Una pregunta.")
    malo["historial"] = [
        {"rol": "asistente", "texto": "Hola."},
        {"rol": "usuario", "texto": "Una pregunta."},
    ]
    with pytest.raises(ValueError, match="roles deben alternar"):
        validar_corpus([malo, _dialogo("CE-X", "evaluacion", "Otra pregunta.")])
    with pytest.raises(ValueError, match="particiones ajuste y evaluacion"):
        validar_corpus([_dialogo("CA-X", "ajuste", "Una pregunta.")])


def test_validar_rechaza_id_repetido_y_campos_vacios():
    with pytest.raises(ValueError, match="id repetido"):
        validar_corpus([_dialogo("X", "ajuste", "Pregunta uno."),
                        _dialogo("X", "evaluacion", "Pregunta dos.")])
    sin_hechos = _dialogo("CA-X", "ajuste", "Pregunta tres.")
    sin_hechos["hechos"] = []
    with pytest.raises(ValueError, match="hechos"):
        validar_corpus([sin_hechos, _dialogo("CE-X", "evaluacion", "Pregunta cuatro.")])
