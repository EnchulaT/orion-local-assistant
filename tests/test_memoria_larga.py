import json

from core import memoria_larga as m


def test_recordar_listar_olvidar(tmp_path):
    ruta = tmp_path / "memoria.db"
    assert m.recordar("mi hermana se llama Ana.", ruta) is True
    assert m.recordar("mi hermana se llama Ana", ruta) is False   # repetido: no se duplica
    m.recordar("me gusta el café", ruta)
    assert m.listar(ruta) == ["mi hermana se llama Ana", "me gusta el café"]
    assert m.olvidar("HERMANA", ruta) == 1
    assert m.olvidar("cafe", ruta) == 1          # sin tildes también
    assert m.listar(ruta) == []
    assert m.olvidar("nada de esto", ruta) == 0


def test_sin_archivo_o_roto(tmp_path):
    ruta = tmp_path / "x.db"
    assert m.listar(ruta) == [] and m.para_prompt(tmp_path / "otro.db") == ""
    roto = tmp_path / "roto.db"
    roto.write_text("no es una base de datos" * 50)
    assert m.listar(roto) == []                        # se aparta y se empieza vacía
    assert (tmp_path / "roto.db.roto").exists()


def test_para_prompt_limita_a_los_ultimos_y_solo_pedidos(tmp_path):
    ruta = tmp_path / "m.db"
    for i in range(15):
        m.recordar(f"dato{i}", ruta)
    m.recordar("le gusta el jazz", ruta, origen="auto")
    linea = m.para_prompt(ruta)
    assert "dato14" in linea and "dato5" in linea and "dato4;" not in linea and "jazz" not in linea


def test_buscar_trae_lo_que_viene_al_caso(tmp_path):
    ruta = tmp_path / "m.db"
    m.recordar("su hermana se llama Ana y vive en Bogotá", ruta)
    m.recordar("le gusta el café sin azúcar", ruta, origen="auto")
    m.recordar("estudia ingeniería en la Universidad del Valle", ruta, origen="auto")
    assert m.buscar("¿cómo se llama mi hermana?", ruta=ruta) == ["su hermana se llama Ana y vive en Bogotá"]
    assert m.buscar("hazme un cafe", ruta=ruta) == ["le gusta el café sin azúcar"]
    assert m.buscar("hola, ¿qué tal?", ruta=ruta) == []         # sin palabras útiles: nada
    assert m.buscar("universidad", n=0, ruta=ruta) == []
    assert m.buscar("algo", ruta=tmp_path / "no_existe.db") == []


def test_con_recuerdos():
    assert m.con_recuerdos("hola", []) == "hola"
    assert "Ana" in m.con_recuerdos("¿y mi hermana?", ["su hermana se llama Ana"])


def test_importa_el_json_viejo(tmp_path):
    (tmp_path / "memoria_larga.json").write_text(json.dumps(["me gusta el té"]), encoding="utf-8")
    assert m.listar(tmp_path / "memoria_larga.db") == ["me gusta el té"]
