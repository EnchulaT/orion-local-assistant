"""C02: particiones estables por sesión y huella, con corpus temporal."""
import csv
import os
import wave

import pytest

from benchmarks.particionar_corpus import (PARTICIONES, actualizar_desde_corpus, agregar_entradas,
                                           asignar_particion, cargar_manifiesto, construir_particiones,
                                           entradas_de_corpus, guardar_manifiesto, huella_audio,
                                           sesion_de, validar_particiones)


def _wav(ruta, relleno=1, cuadros=1600, tasa=16000, canales=1, ancho=2):
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(ancho)
        w.setframerate(tasa)
        w.writeframes(bytes([relleno]) * (cuadros * canales * ancho))


def _csv(ruta, filas):
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["archivo", "texto", "tipo", "sesion"])
        w.writeheader()
        w.writerows(filas)


def test_sesion_explicita_y_heredada_por_mtime(tmp_path):
    ruta = tmp_path / "001_comando.wav"
    _wav(ruta)
    assert sesion_de({"sesion": "S1"}, ruta) == "S1"
    os.utime(ruta, (1797389126, 1797389126))
    assert sesion_de({}, ruta).startswith("mtime-")


def test_huella_depende_del_pcm(tmp_path):
    a, b, c = tmp_path / "a.wav", tmp_path / "b.wav", tmp_path / "c.wav"
    _wav(a, relleno=1)
    _wav(b, relleno=1)
    _wav(c, relleno=2)
    assert huella_audio(a) == huella_audio(b)
    assert huella_audio(a) != huella_audio(c)


def test_particiones_por_sesion_y_asignacion_estable():
    entradas = [
        {"archivo": "a.wav", "sesion": "S1", "huella": "h1"},
        {"archivo": "b.wav", "sesion": "S1", "huella": "h2"},
        {"archivo": "c.wav", "sesion": "S2", "huella": "h3"},
    ]
    registros = construir_particiones(entradas, fijas={"S1": "entrenamiento", "S2": "validacion"})
    assert {r["archivo"]: r["particion"] for r in registros} == {
        "a.wav": "entrenamiento", "b.wav": "entrenamiento", "c.wav": "validacion"}
    assert validar_particiones(registros)["por_particion"] == {"entrenamiento": 2, "validacion": 1}
    assert asignar_particion("S-nueva") == asignar_particion("S-nueva")
    assert asignar_particion("S-nueva") in PARTICIONES
    with pytest.raises(ValueError, match="dos particiones"):
        validar_particiones([*registros, {**registros[0], "archivo": "d.wav", "huella": "h4",
                                          "particion": "evaluacion"}])


def test_contenido_repetido_falla_y_no_se_asigna():
    entradas = [
        {"archivo": "a.wav", "sesion": "S1", "huella": "igual"},
        {"archivo": "b.wav", "sesion": "S2", "huella": "igual"},
    ]
    with pytest.raises(ValueError, match="contenido de audio repetido"):
        construir_particiones(entradas)
    existentes = construir_particiones([entradas[0]], fijas={"S1": "entrenamiento"})
    with pytest.raises(ValueError, match="contenido de audio repetido"):
        agregar_entradas(existentes, [entradas[1]])


def test_agregar_conserva_particiones_y_reutiliza_sesion():
    existentes = construir_particiones(
        [{"archivo": "a.wav", "sesion": "S1", "huella": "h1"}], fijas={"S1": "evaluacion"})
    nuevas = [
        {"archivo": "b.wav", "sesion": "S1", "huella": "h2"},
        {"archivo": "c.wav", "sesion": "S2", "huella": "h3"},
    ]
    resultado = agregar_entradas(existentes, nuevas)
    por_archivo = {r["archivo"]: r for r in resultado}
    assert por_archivo["a.wav"]["particion"] == "evaluacion"
    assert por_archivo["b.wav"]["particion"] == "evaluacion"
    assert por_archivo["c.wav"]["particion"] == asignar_particion("S2")
    assert agregar_entradas(existentes, nuevas) == resultado


def test_manifiesto_temporal_y_corpus_con_sesiones(tmp_path):
    _wav(tmp_path / "001_comando.wav", relleno=1)
    _wav(tmp_path / "002_pausa.wav", relleno=2)
    _csv(tmp_path / "corpus.csv", [
        {"archivo": "001_comando.wav", "texto": "abre spotify", "tipo": "comando", "sesion": "S1"},
        {"archivo": "002_pausa.wav", "texto": "pon algo", "tipo": "pausa", "sesion": "S2"},
    ])
    with pytest.raises(ValueError, match="no hay manifiesto"):
        actualizar_desde_corpus(tmp_path)
    registros, resumen = actualizar_desde_corpus(tmp_path, inicial=True)
    assert resumen["por_particion"] == {"entrenamiento": 2}
    ruta = tmp_path / "particiones.json"
    guardar_manifiesto(ruta, registros)
    assert cargar_manifiesto(ruta) == registros
    # Una toma nueva de una sesión ya existente no cambia las anteriores.
    _wav(tmp_path / "003_comando.wav", relleno=3)
    with open(tmp_path / "corpus.csv", "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=["archivo", "texto", "tipo", "sesion"]).writerow(
            {"archivo": "003_comando.wav", "texto": "abre whatsapp", "tipo": "comando", "sesion": "S1"})
    actualizados, _ = actualizar_desde_corpus(tmp_path)
    assert {r["archivo"]: r["particion"] for r in actualizados}["003_comando.wav"] == "entrenamiento"
    assert [r for r in actualizados if r["archivo"] == "001_comando.wav"] == \
        [r for r in registros if r["archivo"] == "001_comando.wav"]


def test_entradas_de_corpus_lee_sesion_y_huella(tmp_path):
    _wav(tmp_path / "001_comando.wav")
    _csv(tmp_path / "corpus.csv", [
        {"archivo": "001_comando.wav", "texto": "abre spotify", "tipo": "comando", "sesion": "S1"}])
    entradas = entradas_de_corpus(tmp_path)
    assert entradas[0]["sesion"] == "S1" and entradas[0]["huella"].startswith("sha256:")
