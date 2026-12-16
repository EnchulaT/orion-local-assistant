"""E01: inventario local con modelos y resultados sintéticos; no descarga nada."""
import json

from benchmarks.inventariar_modelos import (inventariar_modelos, inventariar_resultados, guardar,
                                             sha256_archivo)


def _escribir(ruta, contenido=b"x"):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)


def test_inventaria_modelos_sin_entrar_en_venvs(tmp_path):
    m = tmp_path / "models"
    _escribir(m / "llm" / "modelo.gguf", b"prueba-1")
    _escribir(m / "llm" / "modelo.anterior.gguf", b"prueba-0")
    _escribir(m / "llm" / "notas.txt", b"meta")
    _escribir(m / "llm" / "copia.gguf", b"prueba-1")
    _escribir(m / "wakeword_x.npz", b"w")
    _escribir(m / "wakeword_x.antes-2026-12-01.npz", b"w0")
    _escribir(m / "vc" / "MeanVC2" / "pesos.pt", b"p")
    _escribir(m / "vc" / "venv-meanvc" / "lib" / "oculto.gguf", b"no")
    _escribir(m / "tts" / "qwen3" / ".venv-convertir" / "oculto.gguf", b"no")
    datos = inventariar_modelos(m, con_huella=True)
    rutas = [r["ruta"] for r in datos["artefactos"]]
    assert all("venv" not in r and ".venv" not in r for r in rutas)
    assert any(r.endswith("llm/modelo.gguf") for r in rutas)
    assert any(r.endswith("vc/MeanVC2/pesos.pt") for r in rutas)
    modelo = next(r for r in datos["artefactos"] if r["ruta"].endswith("llm/modelo.gguf"))
    anterior = next(r for r in datos["artefactos"] if r["ruta"].endswith("llm/modelo.anterior.gguf"))
    notas = next(r for r in datos["artefactos"] if r["ruta"].endswith("llm/notas.txt"))
    assert modelo["grupo"] == "llm" and modelo["tipo"] == "pesos"
    assert anterior["revision"] == "anterior" and anterior["base"] == "llm/modelo.gguf"
    assert notas["tipo"] == "metadato" and notas["formato"] == "txt"
    assert modelo["sha256"] == sha256_archivo(m / "llm" / "modelo.gguf")
    assert any(set(g) == {modelo["ruta"], next(r["ruta"] for r in datos["artefactos"]
                                              if r["ruta"].endswith("llm/copia.gguf"))}
               for g in datos["duplicados_sha256"])
    assert any(set(v["archivos"]) == {modelo["ruta"], anterior["ruta"]} for v in datos["variantes"])
    assert any(set(v["archivos"]) == {next(r["ruta"] for r in datos["artefactos"]
                                           if r["ruta"].endswith("wakeword_x.npz")),
                                      next(r["ruta"] for r in datos["artefactos"]
                                           if r["ruta"].endswith("wakeword_x.antes-2026-12-01.npz"))}
               for v in datos["variantes"])
    sin = inventariar_modelos(m, con_huella=False)
    assert all(r["sha256"] is None for r in sin["artefactos"])


def test_inventaria_resultados_con_titulo(tmp_path):
    r = tmp_path / "results"
    _escribir(r / "a.md", b"# Titulo de prueba\ncontenido\n")
    _escribir(r / "b.csv", b"col1,col2\n1,2\n")
    _escribir(r / "c.json", b"{}\n")
    _escribir(r / "inventario_modelos.json", b"{}")
    _escribir(r / "sub" / "d.md", b"# Otro\n")
    datos = inventariar_resultados(r)
    por_nombre = {x["ruta"].split("/")[-1]: x for x in datos}
    assert por_nombre["a.md"]["titulo"] == "Titulo de prueba"
    assert por_nombre["b.csv"]["titulo"] == "col1,col2"
    assert por_nombre["c.json"]["titulo"] == ""
    assert por_nombre["d.md"]["titulo"] == "Otro"
    assert "inventario_modelos.json" not in por_nombre


def test_guardar_inventario(tmp_path):
    _escribir(tmp_path / "models" / "x.gguf", b"abc")
    datos = inventariar_modelos(tmp_path / "models", con_huella=True)
    ruta = tmp_path / "inventario.json"
    guardar(ruta, {"modelos": datos, "resultados": []})
    assert json.loads(ruta.read_text(encoding="utf-8"))["modelos"]["totales"]["archivos"] == 1
