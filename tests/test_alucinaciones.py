import csv
from pathlib import Path

import pytest

from core.alucinaciones import es_alucinacion

CORPUS = Path(__file__).resolve().parents[1] / "benchmarks" / "corpus" / "corpus.csv"


@pytest.mark.parametrize("texto", [
    "¿Cuáles son las que se han hecho?", "All right.", "¿Qué? ¿Qué? ¿Qué?", "Suscríbete al canal",
    "Gracias por ver el video.", "¿Cuáles son las que se han visto?", "Subtítulos realizados por la comunidad",
])
def test_detecta_alucinaciones(texto):
    assert es_alucinacion(texto)


@pytest.mark.parametrize("texto", ["no, no, no, no quiero", "¿Qué hora es?", "Gracias, BMO, abre Spotify"])
def test_no_rechaza_habla_real(texto):
    assert not es_alucinacion(texto)


def test_ninguna_frase_del_corpus_se_rechaza():
    with open(CORPUS, encoding="utf-8") as f:
        frases = [fila["texto"] for fila in csv.DictReader(f)]
    assert len(frases) == 50
    assert [t for t in frases if es_alucinacion(t)] == []
