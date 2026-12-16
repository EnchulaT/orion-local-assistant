"""core/numeros_habla.py: números y duraciones dichos en español."""
import pytest

from core.numeros_habla import duracion_segundos, numero


@pytest.mark.parametrize("texto, esperado", [
    ("pon un temporizador de diez minutos", 600),
    ("un temporizador de 10 minutos", 600),
    ("Pon un contador de cinco segundos", 5),
    ("con temporizador de un minuto", 60),
    ("avísame en una hora y veinte minutos", 4800),
    ("timer de hora y media", 5400),
    ("dos minutos y medio para el té", 150),
    ("media hora", 1800),
    ("treinta y cinco segundos", 35),
    ("pon un timer", None),
])
def test_duracion_segundos(texto, esperado):
    assert duracion_segundos(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Pon el volumen en cero", 0),
    ("Fija el volumen del televisor en trece", 13),
    ("volumen a treinta y cinco por favor", 35),
    ("sube el volumen 5 puntos", 5),
    ("ponlo en ciento veinte", 120),
    ("sube el volumen de la tele", None),
])
def test_numero(texto, esperado):
    assert numero(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Eso es igual a 107000.", "Eso es igual a ciento siete mil."),
    ("82000 más 25000", "ochenta y dos mil más veinticinco mil"),
    ("540", "quinientos cuarenta"),
    ("21001", "veintiún mil uno"),
    ("31000000", "treinta y un millones"),
    ("10:25, 0012, 3.14, 15,75 y A42", "10:25, 0012, 3.14, 15,75 y A42"),
])
def test_cardinales_para_voz(texto, esperado):
    from core.numeros_habla import numeros_para_voz
    assert numeros_para_voz(texto) == esperado
