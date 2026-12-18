import csv
from pathlib import Path

import pytest

from core.alucinaciones import es_alucinacion

CORPUS = Path(__file__).resolve().parents[1] / "benchmarks" / "corpus" / "corpus.csv"


@pytest.mark.parametrize("texto", [
    "¿Cuáles son las que se han hecho?", "All right.", "¿Qué? ¿Qué? ¿Qué?", "Suscríbete al canal",
    "Gracias por ver el video.", "¿Cuáles son las que se han visto?", "Subtítulos realizados por la comunidad",
    "y no sé y no sé y no sé", "la casa la casa la casa la casa", "hola hola hola",
])
def test_detecta_alucinaciones(texto):
    assert es_alucinacion(texto)


@pytest.mark.parametrize("texto", ["no, no, no, no quiero", "¿Qué hora es?", "Gracias, BMO, abre Spotify",
                                   "apagal modo transcripción el modo perdón el modo hablar",
                                   "Recomiéndame, recomiéndame canciones de salsa"])
def test_no_rechaza_habla_real(texto):
    assert not es_alucinacion(texto)


@pytest.mark.skipif(not CORPUS.exists(), reason="corpus.csv es personal (no versionado)")
def test_ninguna_frase_del_corpus_se_rechaza():
    with open(CORPUS, encoding="utf-8") as f:
        frases = [fila["texto"] for fila in csv.DictReader(f)]
    assert len(frases) >= 50
    assert [t for t in frases if es_alucinacion(t)] == []


# --- Respaldo de whisper cuando Nemotron no oyó nada (logs del 2026-12-03) ---
from core.alucinaciones import es_alucinacion_de_respaldo


def test_respaldo_descarta_las_inventadas():
    for t in ("¿Cuáles son las series?", "¿Cuáles son los que se han visto?", "¿Cuáles son las dos?",
              "¿Cuáles son las que te gustan?", "¿Cuál es el video?", "Motivo.", "Postimo.", "Gracias.",
              "Dios, Dios, Dios, Dios."):
        assert es_alucinacion_de_respaldo(t), t


def test_respaldo_deja_pasar_lo_que_si_se_dijo():
    for t in ("¿Qué hora es?", "Busca tutoriales de maquinaje en YouTube.", "¿Me escuchas?", "Hola.", "No.",
              "Sí.", "Ya por favor"):
        assert not es_alucinacion_de_respaldo(t), t


def test_fuera_del_respaldo_cuales_son_es_pregunta_normal():
    from core.alucinaciones import es_alucinacion
    assert not es_alucinacion("¿Cuáles son los planetas del sistema solar?")


def test_es_basura():
    from core.alucinaciones import es_basura
    for basura in ("", "   ", "[Música]", "(risas)", "[BLANK_AUDIO]", "Eh", "¡¿", "Suscríbete al canal"):
        assert es_basura(basura), basura
    for valida in ("Sí.", "no", "OK", "¿Qué hora es?", "Pon música"):
        assert not es_basura(valida), valida


def test_frase_larga_con_muchos_de_no_es_basura():
    from core.alucinaciones import es_basura
    assert not es_basura("Recuérdame que el viernes de dos a cuatro de la tarde tengo el parcial "
                         "número cuatro de cálculo monovariable")
