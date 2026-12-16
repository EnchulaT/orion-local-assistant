from core.estilo import FiltroFrases
from core.recordatorios import con_sus_palabras


def _dice(filtro, frases):
    return [f for f in frases if filtro.pasa(f)]


def test_charla_una_pregunta_y_nunca_ofertas_genericas():
    frases = ["Hola, me siento bien, gracias por preguntarme.", "¿Cómo estás tú?",
              "¿Hay algo que te gustaría hacer hoy?"]
    assert _dice(FiltroFrases(1), frases) == frases[:2]
    assert _dice(FiltroFrases(1), ["Qué bien.", "¿Qué necesitas hacer hoy?"]) == ["Qué bien."]
    assert _dice(FiltroFrases(1), ["¿Y tú?", "¿Qué más hiciste?"]) == ["¿Y tú?"]


def test_estricto_sin_preguntas_ni_muletilla_inicial():
    frases = ["Entiendo.", "Hoy tienes cita con el médico a las 3 de la tarde.", "¿Qué pasa con eso?"]
    assert _dice(FiltroFrases(0, sin_relleno=True), frases) == [frases[1]]
    assert _dice(FiltroFrases(0, sin_relleno=True), ["Claro que sí, a las 3."]) == ["Claro que sí, a las 3."]


def test_recordatorio_con_sus_palabras_quita_la_pregunta_del_final():
    texto = "Hoy tienes: cita con el médico, a las 3 de la tarde."
    dicho = con_sus_palabras(texto, lambda p: "Entiendo. Hoy a las 3 de la tarde tienes cita con el médico. "
                                              "¿Qué necesitas hacer hoy?")
    assert dicho == "Hoy a las 3 de la tarde tienes cita con el médico."
