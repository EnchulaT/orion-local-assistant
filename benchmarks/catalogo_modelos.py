"""E02: catálogo de modelos y cuantizaciones a partir del inventario de E01.

No descarga nada. Cada artefacto de pesos del inventario recibe formato, cuantización,
motor, licencia y procedencia. Los datos inferidos solo del nombre del archivo se
marcan como no comprobados, igual que las licencias sin declaración local. El catálogo
se guarda en `benchmarks/results/catalogo_modelos.json`.

Uso:
    ./venv/bin/python -m benchmarks.catalogo_modelos --escribir
"""
import argparse
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INVENTARIO = RAIZ / "benchmarks" / "results" / "inventario_modelos.json"
SALIDA = RAIZ / "benchmarks" / "results" / "catalogo_modelos.json"

_FORMATO = {".gguf": "GGUF", ".onnx": "ONNX", ".npz": "NPZ (numpy)", ".npy": "NumPy",
            ".safetensors": "safetensors", ".pt": "PyTorch (.pt)", ".pth": "PyTorch (.pth)"}
_CUANT = re.compile(r"(?<![a-z0-9])(q\d(?:_[a-z0-9]+)+|bf16|f16|f32|int8)(?![a-z0-9])")
_COMPROBADO = {"cuantizacion": "cuantizacion_comprobada", "motor": "motor_comprobado",
                "licencia": "licencia_comprobada", "procedencia": "procedencia_comprobada"}


def cuantizacion_de(ruta, formato):
    """(cuantización, fuente) inferida del nombre; no lee la cabecera del modelo."""
    m = _CUANT.search(ruta.lower())
    if m:
        valor = m.group(1)
        if valor.startswith("q"):
            valor = valor.upper()
        elif valor in ("bf16", "f16", "f32"):
            valor = valor.upper()
        return valor, "nombre de archivo/directorio"
    if formato == ".npz":
        return "no aplica (float64)", "cabezas locales"
    if formato == ".npy":
        return "no aplica (perfil/centroide)", None
    return "no comprobada", None


def _ficha(ruta):
    """Datos de catálogo que no dependen del tamaño ni de la huella."""
    if ruta.startswith("models/llm/Qwen3.5-4B"):
        return _d("Qwen3.5-4B Q4_K_M", "LLM local de apoyo para encargos y razonamiento",
                  "llama.cpp", True, "no comprobada", False, None,
                  "unsloth/Qwen3.5-4B-GGUF (según informe local; sin registro de descarga verificado)",
                  False, "docs/BMO más rápido, más liviano y más preciso_ informe priorizado de STT, LLM y tool calling (diciembre de 2026).md")
    if ruta.startswith("models/llm/Qwen3.5-2B"):
        return _d("Qwen3.5-2B Q4_K_M", "LLM candidato para respuestas rápidas",
                  "llama.cpp", True, "no comprobada", False, None,
                  "unsloth/Qwen3.5-2B-GGUF", True, "docs/orion-progreso.md")
    if ruta.startswith("models/llm/Ternary-Bonsai-2-2B"):
        return _d("Ternary-Bonsai-2 2B Q2_0", "modelo principal del agente (router, tools y resúmenes)",
                  "llama.cpp", True, "no comprobada", False,
                  "el plan local menciona Apache-2.0 para Bonsai de PrismML",
                  "prism-ml/Ternary-Bonsai-2-2B-gguf", True, "benchmarks/results/eleccion_tools.md")
    if ruta.startswith("models/llm/Ternary-Bonsai-2-4B"):
        return _d("Ternary-Bonsai-2 4B Q2_0", "candidato evaluado y conservado",
                  "llama.cpp", True, "no comprobada", False,
                  "el plan local menciona Apache-2.0 para Bonsai de PrismML",
                  "prism-ml/Ternary-Bonsai-2-4B-gguf", True, "benchmarks/results/eleccion_tools.md")
    if ruta.startswith("models/llm/router-bmo-q8_0"):
        return _d("router-bmo Q8_0", "router de tools: FunctionGemma ajustado",
                  "llama.cpp (llama-server)", True, "no comprobada", False, None,
                  "unsloth/functiongemma-270m-it (base) + ajuste local", True, "models/llm/metricas.json")
    if ruta.startswith("models/llm/tiny-aya-global"):
        return _d("Tiny Aya Global Q4_K_M", "modelo de charla por defecto",
                  "llama.cpp", True, "CC-BY-NC (uso personal)", True, "scripts/descargar_modelos.sh",
                  "CohereLabs/tiny-aya-global-GGUF", True, "scripts/descargar_modelos.sh")
    if ruta.startswith("models/sherpa-onnx-nemo-parakeet"):
        return _d("Parakeet TDT 0.6B v3 int8", "STT offline alternativo",
                  "sherpa-onnx", True, "CC-BY-4.0", True,
                  "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/README.md",
                  "nvidia/parakeet-tdt-0.6b-v3 (export ONNX de sherpa-onnx)", True,
                  "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/README.md")
    if ruta.startswith("models/sherpa-onnx-nemotron"):
        return _d("Nemotron 3.5 ASR Streaming 0.6B 560 ms int8", "STT en vivo actual",
                  "sherpa-onnx", True, "OpenMDW-1.1", False,
                  "informe local; el README local del modelo no declara licencia",
                  "nvidia/nemotron-3.5-asr-streaming-0.6b (export ONNX de sherpa-onnx)", True,
                  "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11/README.md")
    if ruta == "models/silero_vad.onnx":
        return _d("Silero VAD", "detección de actividad de voz", "onnxruntime", True,
                  "no comprobada", False, None, "snakers4/silero-vad", True,
                  "scripts/descargar_modelos.sh")
    if ruta == "models/smart-turn-v3.onnx":
        return _d("Smart Turn v3 (CPU)", "detección de fin de turno", "onnxruntime", True,
                  "no comprobada", False, None, "pipecat-ai/smart-turn-v3", True,
                  "scripts/descargar_modelos.sh")
    if ruta.startswith("models/hablante/wespeaker"):
        return _d("WeSpeaker VoxCeleb ResNet34", "verificación de hablante",
                  "sherpa-onnx", True, "no comprobada", False, None,
                  "k2-fsa/sherpa-onnx (wespeaker_en_voxceleb_resnet34)", True,
                  "scripts/descargar_modelos.sh")
    if ruta.startswith("models/hablante/perfil"):
        return _d("Perfil de voz local", "vector de verificación derivado de la voz del usuario",
                  "numpy", True, "no aplica (dato local derivado)", False, None,
                  "derivado localmente", True, "scripts/perfil_voz.py", tipo="auxiliar")
    if ruta.startswith("models/wakeword_"):
        return _d("Cabeza de wake word personal", "detección de la palabra de activación",
                  "numpy + openWakeWord", True, "no comprobada (modelo local)", False, None,
                  "entrenamiento local con grabaciones propias", True, "audio/wakeword_head.py")
    if ruta.startswith("models/tts/centroide_bmo"):
        return _d("Centroide de voz BMO", "referencia para comparar voces sintéticas",
                  "numpy", True, "no aplica (dato local derivado)", False, None,
                  "derivado localmente", True, "models/tts", tipo="auxiliar")
    if ruta.startswith("models/tts/qwen3/hf/"):
        return _d("Qwen3-TTS 12Hz 1.7B Base (pesos HF)", "origen safetensors para convertir a GGUF",
                  "transformers/PyTorch (conversión)", False, "no comprobada", False, None,
                  "Qwen/Qwen3-TTS-12Hz-1.7B-Base", True,
                  "docs/superpowers/plans/2026-12-04-voz-bmo-calidad.md")
    if ruta.startswith("models/tts/qwen3/"):
        return _d("Qwen3-TTS 1.7B Base", "TTS experimental y clonación de voz",
                  "llama.cpp (llama-tts)", False, "no comprobada", False, None,
                  "Qwen/Qwen3-TTS-12Hz-1.7B-Base", True,
                  "docs/superpowers/plans/2026-12-04-voz-bmo-calidad.md")
    if ruta.startswith("models/tts/s2pro/"):
        return _d("Fish S2 Pro", "TTS experimental y clonación de voz",
                  "llama.cpp (llama-tts)", False,
                  "licencia de investigación de Fish Audio (según reporte local)", False,
                  "benchmarks/results/tts_clonacion.md", "ggml-org/s2-pro-GGUF", True,
                  "benchmarks/results/tts_clonacion.md")
    if ruta.startswith("models/vc/MeanVC2/ckpts/pretrained_models/"):
        return _d("MeanVC2", "conversión de voz experimental (descartada para el producto)",
                  "PyTorch", False, "Apache-2.0", True, "models/vc/MeanVC2/README.md",
                  "ASLP-lab/MeanVC2", True, "models/vc/MeanVC2/README.md")
    if ruta.startswith("models/vc/MeanVC2/"):
        return _d("MeanVC2 (componente)", "componente de conversión de voz experimental",
                  "PyTorch", False, "no comprobada (componente de terceros)", False,
                  "models/vc/MeanVC2/README.md", "ASLP-lab/MeanVC2 (paquete)", True,
                  "models/vc/MeanVC2/README.md")
    if ruta.startswith("models/voces/"):
        return _d("Voz colombiana personal", "voz TTS personal en safetensors",
                  "safetensors (motor no comprobado)", False, "no comprobada (voz personal)", False,
                  None, "Gradium Studio (según PENDIENTES.md)", True, "docs/superpowers/PENDIENTES.md")
    return _d("sin ficha", "no comprobado", "no comprobado", False, "no comprobada", False, None,
              "no comprobada", False, None)


def _d(modelo, proposito, motor, motor_ok, licencia, licencia_ok, licencia_fuente,
       procedencia, procedencia_ok, procedencia_fuente, tipo="modelo"):
    return {"modelo": modelo, "proposito": proposito, "motor": motor, "motor_comprobado": motor_ok,
            "licencia": licencia, "licencia_comprobada": licencia_ok, "licencia_fuente": licencia_fuente,
            "procedencia": procedencia, "procedencia_comprobada": procedencia_ok,
            "procedencia_fuente": procedencia_fuente, "tipo": tipo}


def catalogo_desde_inventario(inventario):
    artefactos = [r for r in inventario.get("modelos", {}).get("artefactos", [])
                  if r.get("tipo") == "pesos"]
    filas = []
    for r in artefactos:
        ruta = r["ruta"]
        formato = _FORMATO.get(Path(ruta).suffix.lower(), r.get("formato", "no comprobado"))
        cuantizacion, fuente_cuant = cuantizacion_de(ruta, Path(ruta).suffix.lower())
        f = _ficha(ruta)
        fila = {
            "ruta": ruta, "bytes": r["bytes"], "sha256": r.get("sha256"), "grupo": r.get("grupo"),
            "revision": r.get("revision", "actual"), "tipo": f["tipo"], "modelo": f["modelo"],
            "proposito": f["proposito"], "formato": formato, "formato_comprobado": True,
            "cuantizacion": cuantizacion, "cuantizacion_comprobada": False,
            "cuantizacion_fuente": fuente_cuant, "motor": f["motor"],
            "motor_comprobado": f["motor_comprobado"], "licencia": f["licencia"],
            "licencia_comprobada": f["licencia_comprobada"], "licencia_fuente": f["licencia_fuente"],
            "procedencia": f["procedencia"], "procedencia_comprobada": f["procedencia_comprobada"],
            "procedencia_fuente": f["procedencia_fuente"],
        }
        fila["no_comprobado"] = [campo for campo, clave in _COMPROBADO.items() if not fila[clave]]
        filas.append(fila)
    filas.sort(key=lambda x: x["ruta"])
    resumen = {
        "artefactos": len(filas),
        "modelos": sum(1 for f in filas if f["tipo"] == "modelo"),
        "auxiliares": sum(1 for f in filas if f["tipo"] == "auxiliar"),
        "bytes": sum(f["bytes"] for f in filas),
        "formatos": dict(sorted(Counter(f["formato"] for f in filas).items())),
        "motores": dict(sorted(Counter(f["motor"] for f in filas).items())),
        "no_comprobado": {campo: sum(1 for f in filas if not f[clave])
                          for campo, clave in _COMPROBADO.items()},
    }
    return {"version": 1, "fuente": "benchmarks/results/inventario_modelos.json",
            "generado": datetime.now().astimezone().isoformat(timespec="seconds"),
            "artefactos": filas, "resumen": resumen}


def cargar_inventario(ruta=INVENTARIO):
    ruta = Path(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"falta el inventario de E01: {ruta}; ejecuta benchmarks.inventariar_modelos")
    return json.loads(ruta.read_text(encoding="utf-8"))


def guardar_catalogo(ruta, catalogo):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(catalogo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Catálogo de modelos y cuantizaciones.")
    ap.add_argument("--inventario", default=str(INVENTARIO))
    ap.add_argument("--salida", default=str(SALIDA))
    ap.add_argument("--escribir", action="store_true")
    args = ap.parse_args(argv)
    try:
        catalogo = catalogo_desde_inventario(cargar_inventario(args.inventario))
    except (FileNotFoundError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    if args.escribir:
        guardar_catalogo(args.salida, catalogo)
    r = catalogo["resumen"]
    print(f"Artefactos de pesos: {r['artefactos']} ({r['modelos']} modelos, {r['auxiliares']} auxiliares); "
          f"{r['bytes'] / 1024 ** 3:.1f} GiB")
    print(f"Por motor: {r['motores']}")
    print(f"Sin comprobar: {r['no_comprobado']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
