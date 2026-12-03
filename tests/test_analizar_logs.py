from benchmarks.analizar_logs import es_sospechosa, parsear_linea, resumir

LOG = [
    '[LAT] {"fin_turno": 350, "ruta": "llm", "stt_listo": 3000, "tts_primer_audio": 4000}',
    '[LAT] {"fin_turno": 350, "ruta": "atajo", "stt_listo": 3200, "tts_primer_audio": 3300}',
    "Heard: 'Abre Spotify.'",
    "Heard: '¿Qué? ¿Qué? ¿Qué?'",
    "Heard: 'All right.'",
    "[SHORTCUT] get_time {}",
    "LLM Error: boom",
    "[STATE] algo",
]


def test_parsear_linea():
    assert parsear_linea(LOG[2]) == ("heard", "Abre Spotify.")
    assert parsear_linea(LOG[5]) == ("atajo", "get_time")
    assert parsear_linea(LOG[7]) is None


def test_sospechosas():
    assert es_sospechosa("¿Qué? ¿Qué? ¿Qué?")
    assert es_sospechosa("All right.")
    assert not es_sospechosa("Abre Spotify.")
    assert not es_sospechosa("¿Qué hora es?")


def test_resumir():
    r = resumir(LOG)
    assert r["turnos"] == 2 and r["rutas"] == {"llm": 1, "atajo": 1}
    assert len(r["sospechosas"]) == 2
    assert r["atajos"]["get_time"] == 1 and sum(r["errores"].values()) == 1
