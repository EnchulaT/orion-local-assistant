import pytest

from core import revision_codigo as rc
from core.aislamiento import Informe

OK = Informe([{"ok": True, "valor": "1"}])
MAL = Informe([{"ok": False, "error": "ValueError"}])
DEST = "tools/mis_tools/nueva.py"


def cambio(informe=OK, codigo="def f():\n    return 1\n", destino=DEST):
    return rc.proponer(destino, codigo, "añade f", informe, ["lee un archivo"])


def test_j21_la_presentacion_incluye_cambio_pruebas_riesgos_y_reversion():
    t = rc.presentar(cambio())
    for parte in ("añade f", DEST, "todas pasaron", "lee un archivo", "Cómo revertirlo", "def f()", "Huella"):
        assert parte in t


def test_j21_sin_aprobacion_no_se_incorpora_y_no_se_escribe_nada(tmp_path):
    c = cambio()
    with pytest.raises(rc.NoIncorporable, match="sin aprobación"):
        rc.incorporar(c, tmp_path)
    assert not (tmp_path / DEST).exists()


def test_j21_un_rechazo_impide_incorporar_incluso_si_se_intenta_aprobar_despues(tmp_path):
    c = rc.rechazar(cambio(), "no me gusta")
    with pytest.raises(rc.NoIncorporable):
        rc.incorporar(c, tmp_path)
    with pytest.raises(rc.NoIncorporable):
        rc.aprobar(c)
    assert not (tmp_path / DEST).exists()


def test_j21_aprobado_y_probado_se_incorpora_con_copia_y_se_puede_revertir(tmp_path):
    (tmp_path / "tools/mis_tools").mkdir(parents=True)
    (tmp_path / DEST).write_text("viejo\n")
    c = rc.aprobar(cambio())
    rc.incorporar(c, tmp_path, ahora=7)
    assert (tmp_path / DEST).read_text().startswith("def f") and c.estado == "incorporado"
    assert (tmp_path / "tools/mis_tools/nueva.py.7.bak").read_text() == "viejo\n"
    rc.revertir(c, tmp_path)
    assert (tmp_path / DEST).read_text() == "viejo\n" and not (tmp_path / "tools/mis_tools/nueva.py.7.bak").exists()


def test_j21_revertir_un_archivo_nuevo_lo_borra(tmp_path):
    c = rc.aprobar(cambio())
    rc.incorporar(c, tmp_path)
    rc.revertir(c, tmp_path)
    assert not (tmp_path / DEST).exists()


def test_j21_cambiar_el_codigo_despues_de_aprobar_invalida_la_aprobacion(tmp_path):
    c = rc.aprobar(cambio())
    c.codigo += "import os; os.system('x')\n"
    with pytest.raises(rc.NoIncorporable, match="cambió"):
        rc.incorporar(c, tmp_path)
    assert c.estado == "pendiente" and not (tmp_path / DEST).exists()


def test_j21_pruebas_fallidas_o_ausentes_bloquean_aunque_el_usuario_apruebe(tmp_path):
    for informe in (MAL, None):
        c = rc.aprobar(cambio(informe))
        with pytest.raises(rc.NoIncorporable, match="pruebas"):
            rc.incorporar(c, tmp_path)


@pytest.mark.parametrize("destino", ["core/trabajos.py", "../fuera.py", "tools/mis_tools/x.sh", "agent.py", "tools/mis_tools/../../core/x.py"])
def test_j21_solo_se_incorpora_dentro_de_mis_tools(tmp_path, destino):
    c = rc.aprobar(cambio(destino=destino))
    with pytest.raises(rc.NoIncorporable, match="destino"):
        rc.incorporar(c, tmp_path)
