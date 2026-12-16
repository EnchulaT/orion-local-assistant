"""C05: vocabulario personal y recuento por categoría/partición con textos sintéticos."""
import json

from benchmarks.etiquetar_terminos import contar_terminos, generar, guardar, leer_particiones


def _fila(datos, termino):
    return next(t for t in datos["terminos"] if t["termino"] == termino)


def test_cuenta_terminos_por_categoria_y_particion():
    referencias = [
        {"archivo": "a.wav", "texto": "Orión pon Spotify y Spotify"},
        {"archivo": "b.wav", "texto": "Bad Bunny en YouTube"},
        {"archivo": "c.wav", "texto": "mi programa no tiene ramas"},
    ]
    particiones = {"a.wav": "entrenamiento", "b.wav": "validacion", "c.wav": "evaluacion"}
    terminos = [("Orión", "asistente"), ("Spotify", "musica"), ("YouTube", "musica"),
                ("Bad Bunny", "musica"), ("RAM", "servidor")]
    datos = contar_terminos(referencias, particiones, terminos)
    assert _fila(datos, "Orión")["ejemplos"] == 1
    assert _fila(datos, "Spotify")["ocurrencias"] == 2
    assert _fila(datos, "Spotify")["por_particion"]["entrenamiento"] == {"ejemplos": 1, "ocurrencias": 2}
    assert _fila(datos, "Bad Bunny")["por_particion"]["validacion"] == {"ejemplos": 1, "ocurrencias": 1}
    assert _fila(datos, "RAM")["ejemplos"] == 0
    musica = datos["por_categoria"]["musica"]
    assert musica["ejemplos"] == 2 and musica["ocurrencias"] == 4
    assert musica["por_particion"]["entrenamiento"] == {"ejemplos": 1, "ocurrencias": 2}
    assert musica["por_particion"]["validacion"] == {"ejemplos": 1, "ocurrencias": 2}
    assert musica["por_particion"]["evaluacion"] == {"ejemplos": 0, "ocurrencias": 0}
    assert "RAM" in datos["terminos_sin_ejemplos"]


def test_mayusculas_tildes_y_palabras_completas():
    referencias = [{"archivo": "a.wav", "texto": "ORION y bad bunny; el programa usa cpu"},
                   {"archivo": "b.wav", "texto": "bad bunnys no es el grupo"}]
    terminos = [("Orión", "asistente"), ("Bad Bunny", "musica"), ("CPU", "servidor")]
    datos = contar_terminos(referencias, {"a.wav": "entrenamiento"}, terminos)
    assert _fila(datos, "Orión")["ejemplos"] == 1
    assert _fila(datos, "Bad Bunny")["ejemplos"] == 1
    assert _fila(datos, "CPU")["ejemplos"] == 1
    assert _fila(datos, "Bad Bunny")["archivos"] == ["a.wav"]


def test_sin_particion_y_lectura_de_manifiesto(tmp_path):
    (tmp_path / "particiones.json").write_text(json.dumps({"registros": [
        {"archivo": "a.wav", "particion": "entrenamiento"}]}), encoding="utf-8")
    assert leer_particiones(tmp_path) == {"a.wav": "entrenamiento"}
    datos = contar_terminos([{"archivo": "b.wav", "texto": "Spotify"}], {}, [("Spotify", "musica")])
    assert _fila(datos, "Spotify")["por_particion"]["sin_particion"]["ejemplos"] == 1


def test_generar_y_guardar_corpus_temporal(tmp_path):
    (tmp_path / "corpus.csv").write_text(
        "archivo,texto,tipo,sesion\na.wav,Spotify y YouTube,comando,S1\n", encoding="utf-8")
    (tmp_path / "particiones.json").write_text(json.dumps({"registros": [
        {"archivo": "a.wav", "particion": "entrenamiento"}]}), encoding="utf-8")
    datos = generar(tmp_path, [("Spotify", "musica"), ("YouTube", "musica")])
    assert datos["grabaciones"] == 1
    assert _fila(datos, "Spotify")["ejemplos"] == 1 and _fila(datos, "YouTube")["ejemplos"] == 1
    ruta = tmp_path / "terminos_personales.json"
    guardar(ruta, datos)
    assert json.loads(ruta.read_text(encoding="utf-8"))["grabaciones"] == 1
