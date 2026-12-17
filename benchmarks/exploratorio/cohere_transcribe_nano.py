"""E10: transcribe el corpus con Cohere Transcribe 2 Nano. NO se corre con el venv del proyecto (necesita PyTorch y
Transformers >= 5.27 con Python >= 3.11): se lanzó en un entorno aparte con `python -I`.
Uso: python -I cohere_transcribe_nano.py <carpeta con modelo/ y donde escribir transcripciones.json> <benchmarks/corpus>
Los resultados se comparan con `benchmarks.metricas.errores_palabras`; ver benchmarks/results/e10_cohere_transcribe.md.
"""
import csv, json, os, resource, sys, time
from pathlib import Path
os.environ["HF_HUB_OFFLINE"] = "1"
import numpy as np, soundfile as sf, torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
torch.set_num_threads(4)
raiz = Path(sys.argv[2]); salida = Path(sys.argv[1]) / "transcripciones.json"
t0 = time.perf_counter()
modelo_id = sys.argv[1] + "/modelo"
proc = AutoProcessor.from_pretrained(modelo_id)
modelo = AutoModelForSpeechSeq2Seq.from_pretrained(modelo_id)
carga = time.perf_counter() - t0
filas = list(csv.DictReader(open(raiz / "corpus.csv", encoding="utf-8")))
res = []
for f in filas:
    if not f["archivo"].endswith(".wav") or not (raiz / f["archivo"]).exists():
        continue
    audio, sr = sf.read(raiz / f["archivo"], dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    assert sr == 16000, sr
    t = time.perf_counter()
    entradas = proc.apply_transcription_request(audio, language="es").to(modelo.device, dtype=modelo.dtype)
    with torch.inference_mode():
        salida_ids = modelo.generate(**entradas)
    texto = proc.decode(salida_ids, skip_special_tokens=True, audio_chunk_index=entradas["audio_chunk_index"])[0]
    res.append({"archivo": f["archivo"], "tipo": f["tipo"], "ref": f["texto"], "hyp": texto, "s": round(time.perf_counter() - t, 3), "dur": round(len(audio) / sr, 2)})
json.dump({"carga_s": round(carga, 1), "rss_max_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, "res": res}, open(salida, "w"), ensure_ascii=False)
print("ok", len(res))
