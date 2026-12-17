#!/usr/bin/env python3
"""Cola de descargas de R21/R19/J04/J16 (autorizadas por el usuario el 2026-12-17). Reanudable e idempotente.

Usa `core/descargador.py` (R19.d): reanudación con 206 + Content-Range verificados, SHA-256 de Hugging Face, una sola
instancia por archivo, espera progresiva, y NO descarga sobre una conexión de uso medido (datos móviles) salvo
`--permitir-medida`, con `--presupuesto-mb` por día. De la mayor prioridad a la menor y, a igual prioridad, de la más
pequeña a la más grande. El progreso va a `logs/descargas_r21.log`. Pausa: `touch logs/descargas.pausa`.

    nohup setsid ./venv/bin/python scripts/cola_descargas_r21.py > /dev/null 2>&1 &
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from core import descargador as dl  # noqa: E402
LOG = RAIZ / "logs" / "descargas_r21.log"
# (repositorio, archivo, destino relativo a la raíz, revisión)
COLA = [
    ("cstr/multilingual-e5-small-GGUF", "multilingual-e5-small-q8_0.gguf", "models/embeddings", "main"),
    ("ggml-org/embeddinggemma-300M-GGUF", "embeddinggemma-300M-Q8_0.gguf", "models/embeddings", "main"),
    ("LiquidAI/LFM3-VL-2B-GGUF", "mmproj-LFM3-VL-2B-Q8_0.gguf", "models/llm/vision", "main"),
    ("ggml-org/bge-m3-Q8_0-GGUF", "bge-m3-q8_0.gguf", "models/embeddings", "main"),
    ("LiquidAI/LFM3-VL-2B-GGUF", "LFM3-VL-2B-Q4_K_M.gguf", "models/llm/vision", "main"),
    ("google/gemma-4-E2B-it-qat-q4_0-gguf", "gemma-4-E2B_q4_0-it.gguf", "models/llm", "675cff42a74c774d6cb76f76d8eacb49b48c9b93"),
    ("google/gemma-4-E2B-it-qat-q4_0-gguf", "gemma-4-E2B-it-mmproj.gguf", "models/llm/vision", "675cff42a74c774d6cb76f76d8eacb49b48c9b93"),
    ("nvidia/NVIDIA-Nemotron-3.5-Bolt-E2B-2GB", "Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf", "models/llm", "main"),
]


def log(*a):
    linea = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(map(str, a))
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a") as f:
        f.write(linea + "\n")


def api(ruta):
    with urllib.request.urlopen(urllib.request.Request(f"https://huggingface.co/api/{ruta}"), timeout=30) as r:
        return json.load(r)


def metadatos(repo, archivo, rev):
    for f in api(f"models/{repo}/tree/{rev}"):
        if f["path"] == archivo:
            return int(f.get("lfs", {}).get("size", f["size"])), (f.get("lfs") or {}).get("oid")
    raise FileNotFoundError(f"{repo}/{archivo}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--permitir-medida", action="store_true", help="descargar aunque la conexión sea de uso medido")
    ap.add_argument("--presupuesto-mb", type=int, default=None, help="tope diario sobre conexión medida")
    ap.add_argument("--prioridad", action="append", default=[], help="archivo=N (mayor primero)")
    args = ap.parse_args(argv)
    prioridades = {k: int(v) for k, _, v in (x.partition("=") for x in args.prioridad)}
    log("cola iniciada", "(medida permitida)" if args.permitir_medida else "(sin datos medidos)")
    presupuesto = dl.Presupuesto(RAIZ / "logs" / "descargas_datos.json",
                                 args.presupuesto_mb * 1_000_000 if args.presupuesto_mb is not None else None)
    control = dl.Control(RAIZ / "logs" / "descargas.pausa")
    elementos = []
    for repo, archivo, destino, rev in COLA:
        try:
            tam, oid = metadatos(repo, archivo, rev)
        except Exception as exc:
            log("sin metadatos", archivo, type(exc).__name__)
            continue
        elementos.append({"destino": archivo, "dir": destino, "repo": repo, "rev": rev, "tam": tam, "sha": oid,
                          "prioridad": prioridades.get(archivo, 0)})

    def fabricar(e):
        url = f"https://huggingface.co/{e['repo']}/resolve/{e['rev']}/{e['destino']}"
        return dl.Descarga(url, RAIZ / e["dir"] / e["destino"], tam=e["tam"], sha=e["sha"], log=log, control=control,
                           permitir_medida=args.permitir_medida, presupuesto=presupuesto)
    dl.Cola(elementos, log=log).correr(fabricar)
    log("cola terminada")


if __name__ == "__main__":
    sys.exit(main())
