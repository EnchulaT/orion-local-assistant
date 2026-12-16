from benchmarks.evaluar_wakeword import eventos, recall


def test_recall():
    assert recall([0.9, 0.45, 0.3, 0.6], 0.5) == 0.5
    assert recall([], 0.5) == 0.0


def test_eventos_cuenta_cruces_y_respeta_el_refractario():
    serie = [(0, 0.1), (1, 0.8), (2, 0.9), (3, 0.1), (4, 0.7), (5, 0.1), (8, 0.6)]
    assert eventos(serie, 0.5, refractario_s=2.0) == 3      # t=1, t=4 y t=8
    assert eventos(serie, 0.5, refractario_s=5.0) == 2      # t=4 cae dentro del refractario de t=1
    assert eventos(serie, 0.95) == 0


def test_negativos_excluyen_la_palabra_entrenada(tmp_path, monkeypatch):
    from benchmarks import evaluar_wakeword as evaluar

    monkeypatch.setattr(evaluar, "DIR_CORPUS", tmp_path)
    (tmp_path / "corpus.csv").write_text(
        'archivo,texto\n1.wav,"Orión, abre Spotify"\n2.wav,ORION… qué hora es\n'
        '3.wav,BMO despierta\n4.wav,habla de aviones\n', encoding="utf-8")
    assert [p.name for p in evaluar.negativos_del_corpus("orion")] == ["3.wav", "4.wav"]
    assert [p.name for p in evaluar.negativos_del_corpus()] == ["1.wav", "2.wav", "4.wav"]
