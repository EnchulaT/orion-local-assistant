"""E02: catálogo de modelos con un inventario sintético; no descarga nada."""
import json

from benchmarks.catalogo_modelos import (catalogo_desde_inventario, cuantizacion_de, guardar_catalogo,
                                          cargar_inventario)


def _artefacto(ruta, tipo="pesos", formato="gguf", bytes_=100, revision="actual", grupo="llm"):
    return {"ruta": ruta, "tipo": tipo, "formato": formato, "bytes": bytes_, "sha256": "abc",
            "revision": revision, "grupo": grupo}


def test_catalogo_excluye_metadatos_y_marca_comprobados():
    inventario = {"modelos": {"artefactos": [
        _artefacto("models/llm/tiny-aya-global-q4_k_m.gguf", bytes_=123),
        _artefacto("models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/encoder.int8.onnx",
                   formato="onnx", bytes_=456, grupo="stt"),
        _artefacto("models/llm/desconocido-q4_k_m.gguf", bytes_=789),
        _artefacto("models/llm/notas.txt", tipo="metadato", formato="txt", bytes_=1),
    ]}}
    catalogo = catalogo_desde_inventario(inventario)
    por_ruta = {f["ruta"]: f for f in catalogo["artefactos"]}
    assert len(por_ruta) == 3 and "models/llm/notas.txt" not in por_ruta
    aya = por_ruta["models/llm/tiny-aya-global-q4_k_m.gguf"]
    assert aya["formato"] == "GGUF" and aya["cuantizacion"] == "Q4_K_M"
    assert aya["motor"] == "llama.cpp" and aya["motor_comprobado"]
    assert aya["licencia"] == "CC-BY-NC (uso personal)" and aya["licencia_comprobada"]
    assert aya["procedencia_comprobada"] and "cuantizacion" in aya["no_comprobado"]
    assert "licencia" not in aya["no_comprobado"]
    parakeet = por_ruta["models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/encoder.int8.onnx"]
    assert parakeet["formato"] == "ONNX" and parakeet["cuantizacion"] == "int8"
    assert parakeet["motor"] == "sherpa-onnx" and parakeet["licencia"] == "CC-BY-4.0"
    assert parakeet["licencia_comprobada"]
    desconocido = por_ruta["models/llm/desconocido-q4_k_m.gguf"]
    assert desconocido["modelo"] == "sin ficha" and desconocido["motor"] == "no comprobado"
    assert {"motor", "licencia", "procedencia"} <= set(desconocido["no_comprobado"])
    resumen = catalogo["resumen"]
    assert resumen["artefactos"] == 3 and resumen["bytes"] == 1368
    assert resumen["motores"]["llama.cpp"] == 1


def test_cuantizacion_por_nombre_y_npz():
    assert cuantizacion_de("models/llm/Qwen3.5-2B-Q4_K_M.gguf", ".gguf") == \
        ("Q4_K_M", "nombre de archivo/directorio")
    assert cuantizacion_de("models/tts/s2pro/mmproj-s2-pro-BF16.gguf", ".gguf") == \
        ("BF16", "nombre de archivo/directorio")
    assert cuantizacion_de("models/wakeword_oriel.npz", ".npz")[0] == "no aplica (float64)"
    assert cuantizacion_de("models/hablante/wespeaker_en_voxceleb_resnet34.onnx", ".onnx") == \
        ("no comprobada", None)


def test_guardar_catalogo_y_leer_inventario(tmp_path):
    inv = tmp_path / "inventario.json"
    inv.write_text(json.dumps({"modelos": {"artefactos": []}}), encoding="utf-8")
    assert cargar_inventario(inv)["modelos"]["artefactos"] == []
    catalogo = catalogo_desde_inventario(cargar_inventario(inv))
    salida = tmp_path / "catalogo.json"
    guardar_catalogo(salida, catalogo)
    assert json.loads(salida.read_text(encoding="utf-8"))["resumen"]["artefactos"] == 0
