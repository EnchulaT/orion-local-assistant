import csv
import os

import pytest

from benchmarks.metricas import calcular_wer

MODELO = "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
CORPUS = "benchmarks/corpus/corpus.csv"
pytestmark = pytest.mark.skipif(not (os.path.isdir(MODELO) and os.path.exists(CORPUS)),
                                reason="falta el modelo de Parakeet o el corpus")


def test_transcribe_un_comando_del_corpus():
    """Comprueba que Parakeet está bien conectado (no su calidad: eso es la Tarea 26).

    Usa el comando más largo: en uno de 2 palabras un solo error ya da WER 0,5
    («abre spotify» → «Habrá Spotify»), y eso no indica un modelo mal cargado.
    """
    from audio.stt_parakeet import ParakeetSTT
    with open(CORPUS, encoding="utf-8") as f:
        comandos = [r for r in csv.DictReader(f) if r["tipo"] == "comando"]
    fila = max(comandos, key=lambda r: len(r["texto"].split()))
    texto = ParakeetSTT(MODELO).transcribe(f"benchmarks/corpus/{fila['archivo']}")
    assert texto
    assert calcular_wer(fila["texto"], texto) < 0.5, f"ref={fila['texto']!r} hyp={texto!r}"
