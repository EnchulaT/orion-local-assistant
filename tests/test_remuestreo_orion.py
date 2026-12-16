from benchmarks.remuestreo_orion import BUS_RATE, DURACION, FRAME_SAMPLES, medir, metricas, tono


def test_misma_duracion_y_16k_sin_error():
    resultado = medir()
    esperadas = int(DURACION * BUS_RATE)
    assert resultado["16k"]["muestras"] == resultado["48k"]["muestras"] == esperadas
    assert resultado["16k"]["duracion_s"] == resultado["48k"]["duracion_s"] == DURACION
    assert resultado["16k"]["error_max"] == 0
    assert resultado["16k"]["snr_db"] is None
    assert resultado["48k"]["error_max"] > 0


def test_metricas_detectan_un_salto_en_el_borde_del_frame():
    referencia = tono(BUS_RATE, 1.0)
    muestras = referencia.copy()
    muestras[FRAME_SAMPLES] += 0.5
    resultado = metricas(muestras, referencia)
    assert resultado["error_max"] >= 0.5
    assert resultado["snr_db"] < 50
    assert resultado["error_borde_rms"] > resultado["error_interior_rms"]
