from benchmarks import medir_extremo_a_extremo as m


def test_resumen_da_muestra_percentiles_y_maximo():
    r = m.resumen([float(x) for x in range(1, 21)])
    assert r == {"n": 20, "p50": 10.0, "p95": 19.0, "max": 20.0}


def test_resumen_sin_muestras_no_inventa_cifras():
    assert m.resumen([]) == {"n": 0, "p50": None, "p95": None, "max": None}


def test_primera_frase_usa_el_mismo_corte_que_el_agente():
    assert m.hay_fragmento("Claro que sí. Y además", 6)
    assert not m.hay_fragmento("Claro que", 6)


def test_informe_separa_frio_y_caliente_sin_texto_del_usuario():
    turno = {"stt_ms": 100.0, "orden_total_ms": 300.0, "cpu_s": 1.0, "ruta": "atajo", "texto": "secreto"}
    md = m.a_markdown({"frio": [turno], "caliente": [turno, turno], "memoria_max_mib": 2048.0,
                       "por_proceso": {"modelo": 1000.0}, "entorno": "x"})
    assert "Frío" in md and "Caliente" in md and "2048" in md and "p95" in md
    assert "secreto" not in md
