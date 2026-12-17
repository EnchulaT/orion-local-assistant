import pytest

from core import revision_codigo as rc
from core.aislamiento import Informe

CODIGO = "def f():\n    return 1\n"
OK = Informe([{"ok": True, "valor": "1"}], aislado=True, huella=rc.huella(CODIGO))
MAL = Informe([{"ok": False, "error": "ValueError"}], aislado=True, huella=rc.huella(CODIGO))
DEST = "tools/mis_tools/nueva.py"


def cambio(informe=OK, codigo=CODIGO, destino=DEST):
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


def test_r01_un_informe_sin_aislamiento_real_no_permite_incorporar(tmp_path):
    sin = Informe([{"ok": True, "valor": "1"}], abortado="sin_aislamiento", aislado=False, huella=rc.huella(CODIGO))
    c = rc.aprobar(cambio(sin))
    assert "aislamiento" in c.pruebas_detalle
    with pytest.raises(rc.NoIncorporable, match="pruebas"):
        rc.incorporar(c, tmp_path)
    forjado = Informe([{"ok": True, "valor": "1"}], aislado=False, huella=rc.huella(CODIGO))
    with pytest.raises(rc.NoIncorporable, match="pruebas"):
        rc.incorporar(rc.aprobar(cambio(forjado)), tmp_path)


def test_r01_pruebas_de_otro_codigo_no_valen_para_este(tmp_path):
    c = rc.aprobar(cambio(OK, codigo="def f():\n    import os\n    return os.getcwd()\n"))
    assert not c.pruebas_ok and "OTRO código" in c.pruebas_detalle
    with pytest.raises(rc.NoIncorporable, match="pruebas"):
        rc.incorporar(c, tmp_path)


def test_r01_pruebas_reales_en_sandbox_permiten_incorporar_lo_mismo_que_se_probo(tmp_path):
    from core.aislamiento import probar
    f = tmp_path / "h.py"
    f.write_text(CODIGO)
    inf = probar(f, [{"funcion": "f"}])
    assert inf.todo_ok
    c = rc.aprobar(rc.proponer(DEST, CODIGO, "f", inf))
    rc.incorporar(c, tmp_path / "proy")
    assert (tmp_path / "proy" / DEST).read_text() == CODIGO
    c2 = rc.aprobar(rc.proponer(DEST, CODIGO + "# distinto\n", "f", inf))      # informe del código anterior
    with pytest.raises(rc.NoIncorporable, match="pruebas"):
        rc.incorporar(c2, tmp_path / "proy")
