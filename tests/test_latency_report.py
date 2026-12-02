from benchmarks.latency_report import parsear_lineas, resumir

LINEAS = [
    'basura',
    '[LAT] {"ruta": "llm", "fin_habla": 0, "fin_turno": 700, "tts_primer_audio": 2100}',
    'x [LAT] {"ruta": "llm", "fin_habla": 0, "fin_turno": 650, "tts_primer_audio": 1900}',
    '[LAT] {roto',
    '[LAT] {"ruta": "atajo", "fin_habla": 0, "fin_turno": 720, "tts_primer_audio": 1500}',
]


def test_parsea_solo_validas():
    assert len(parsear_lineas(LINEAS)) == 3


def test_resumen_por_ruta():
    r = resumir(parsear_lineas(LINEAS))
    assert r["llm"]["tts_primer_audio"] == {"n": 2, "p50": 1900, "p90": 2100, "max": 2100}
    assert r["atajo"]["fin_turno"]["n"] == 1
    assert "ruta" not in r["llm"]
