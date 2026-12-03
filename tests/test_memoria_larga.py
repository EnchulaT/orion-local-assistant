from core import memoria_larga as m


def test_recordar_listar_olvidar(tmp_path):
    ruta = tmp_path / "memoria.json"
    m.recordar("mi hermana se llama Ana.", ruta)
    m.recordar("mi hermana se llama Ana", ruta)  # repetido: no se duplica
    m.recordar("me gusta el café", ruta)
    assert m.listar(ruta) == ["mi hermana se llama Ana", "me gusta el café"]
    assert m.olvidar("HERMANA", ruta) == 1
    assert m.listar(ruta) == ["me gusta el café"]
    assert m.olvidar("nada de esto", ruta) == 0


def test_sin_archivo_o_roto(tmp_path):
    ruta = tmp_path / "x.json"
    assert m.listar(ruta) == [] and m.para_prompt(ruta) == ""
    ruta.write_text("no es json")
    assert m.listar(ruta) == []


def test_para_prompt_limita_a_los_ultimos(tmp_path):
    ruta = tmp_path / "m.json"
    for i in range(15):
        m.recordar(f"dato{i}", ruta)
    linea = m.para_prompt(ruta)
    assert "dato14" in linea and "dato5" in linea and "dato4;" not in linea
