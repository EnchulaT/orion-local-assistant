from benchmarks.evaluar_wakeword import eventos, recall


def test_recall():
    assert recall([0.9, 0.45, 0.3, 0.6], 0.5) == 0.5
    assert recall([], 0.5) == 0.0


def test_eventos_cuenta_cruces_y_respeta_el_refractario():
    serie = [(0, 0.1), (1, 0.8), (2, 0.9), (3, 0.1), (4, 0.7), (5, 0.1), (8, 0.6)]
    assert eventos(serie, 0.5, refractario_s=2.0) == 3      # t=1, t=4 y t=8
    assert eventos(serie, 0.5, refractario_s=5.0) == 2      # t=4 cae dentro del refractario de t=1
    assert eventos(serie, 0.95) == 0
