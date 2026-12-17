import pytest

from core import fallos as fl


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "f.db")


def test_j19_depura_datos_personales_y_secretos():
    t = fl.depurar("No abrió /home/aln/Proyectos/x en 192.168.1.20 para ana@correo.com token=abc123 tel 3001234567 "
                   "frase «pon música de mi familia» línea 4021")
    for dato in ("aln", "192.168", "ana@", "abc123", "3001234567", "música de mi familia", "4021"):
        assert dato not in t
    assert "<ruta>" in t and "<ip>" in t and "<correo>" in t and "<secreto>" in t


def test_j19_agrupa_por_causa_aunque_cambien_los_detalles(db):
    a = fl.registrar("tts", ValueError("frase 12 de /home/aln/a.wav falló"), db)
    b = fl.registrar("tts", ValueError("frase 99 de /home/otro/b.wav falló"), db)
    c = fl.registrar("tts", KeyError("otra cosa"), db)
    assert a == b and a != c


def test_j19_solo_hay_propuesta_con_repeticion_y_nunca_se_duplica(db):
    for _ in range(2):
        fl.registrar("stt", RuntimeError("modelo no cargó"), db)
    assert fl.propuestas(db, min_veces=3) == []
    fl.registrar("stt", RuntimeError("modelo no cargó"), db)
    [p] = fl.propuestas(db, min_veces=3)
    assert p.estado == "pendiente" and p.veces == 3 and "stt" in p.titulo and "modelo no cargó" in p.detalle
    fl.registrar("stt", RuntimeError("modelo no cargó"), db)
    [p2] = fl.propuestas(db, min_veces=3)
    assert p2.causa == p.causa and p2.veces == 4


def test_j19_las_propuestas_nacen_pendientes_y_solo_el_usuario_las_resuelve(db):
    for _ in range(3):
        c = fl.registrar("red", ConnectionError("sin red"), db)
    fl.propuestas(db)
    with pytest.raises(ValueError):
        fl.resolver(c, "pendiente", db)                       # no se puede «auto-resolver» a pendiente ni a otro inventado
    with pytest.raises(ValueError):
        fl.resolver(c, "aplicada", db)
    fl.resolver(c, "rechazada", db)
    assert fl.propuestas(db)[0].estado == "rechazada"         # un rechazo no se reabre aunque sigan los fallos
    fl.registrar("red", ConnectionError("sin red"), db)
    assert fl.propuestas(db)[0].estado == "rechazada"
    with pytest.raises(KeyError):
        fl.resolver("nada", "hecha", db)


def test_j19_orden_por_repeticiones(db):
    for _ in range(3):
        fl.registrar("a", OSError("x"), db)
    for _ in range(5):
        fl.registrar("b", OSError("y"), db)
    assert [p.componente for p in fl.propuestas(db)] == ["b", "a"]
