"""J04: el banco de recuperación es coherente y mide lo que dice (sin modelos ni llama.cpp)."""
from benchmarks import benchmark_recuperacion as b
from benchmarks.corpus_recuperacion import CASOS, DISTRACTORES


def test_corpus_sin_repetidos_y_con_distractores():
    hechos, consultas, esperado = b.corpus()
    assert len(set(hechos)) == len(hechos) == len(CASOS) + len(DISTRACTORES)
    assert len(consultas) == len(esperado) == 2 * len(CASOS)
    assert esperado[:len(CASOS)] == esperado[len(CASOS):] == list(range(len(CASOS)))


def test_las_parafrasis_casi_no_comparten_palabras_con_su_hecho():
    from core.memoria_larga import palabras_clave
    comparten = sum(1 for h, _, p in CASOS if set(palabras_clave(h)) & set(palabras_clave(p)))
    assert comparten <= len(CASOS) // 5          # es una prueba de significado, no de palabras


def test_puntuar_cuenta_top1_y_top3_por_grupo():
    n = 2
    esperado = [0, 1, 0, 1]
    rankings = [[0, 5], [3, 1], [9, 8, 0], []]
    p = b.puntuar(rankings, esperado, n)
    assert p["literales"] == (1, 2, 2) and p["paráfrasis"] == (0, 1, 2)


def test_fts5_real_encuentra_los_literales(tmp_path):
    hechos, consultas, esperado = b.corpus()
    rankings, ms, rss, _ = b.con_fts5(hechos, consultas)
    p = b.puntuar(rankings, esperado, len(CASOS))
    assert p["literales"][0] >= len(CASOS) - 2 and rss == 0 and ms < 50
