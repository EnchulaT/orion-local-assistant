#!/usr/bin/env python3
"""C06: línea base reproducible del reconocimiento de voz sobre la partición de VALIDACIÓN.

WER = (sustituciones + omisiones + inserciones) / palabras de referencia, con la normalización de
`benchmarks.metricas._normalizar` (minúsculas, sin tildes ni puntuación; versión «norm-1»). Además se desglosa el
acierto por categoría de palabra de referencia: nombres propios (los términos de C05), números y negaciones.
Se anotan el motor, su modelo (nombre y huella del archivo) y la versión de sherpa-onnx para poder repetirlo.

Uso (corre el motor de verdad sobre las tomas de validación; tarda unos minutos):
    ./venv/bin/python -m benchmarks.linea_base_stt --salida benchmarks/results/stt_linea_base
Las transcripciones NO se guardan (son la voz del usuario): solo números agregados.
"""
import argparse
import contextlib
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from benchmarks.metricas import _normalizar  # noqa: E402

NORMALIZACION = "norm-1"
NEGACIONES = {"no", "nunca", "jamas", "tampoco", "ni", "sin", "nada", "nadie", "ninguno", "ninguna"}
NUMEROS = {"cero", "uno", "un", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once",
           "doce", "trece", "catorce", "quince", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta",
           "ochenta", "noventa", "cien", "ciento", "mil", "medio", "media", "primero", "segundo", "tercero"}


def alinear(ref, hip):
    """Alineación de Levenshtein entre las palabras de referencia y de la hipótesis.
    → ([(palabra_ref, 'ok'|'sub'|'del')], inserciones)."""
    r, h = _normalizar(ref).split(), _normalizar(hip).split()
    n, m = len(r), len(h)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (r[i - 1] != h[j - 1]))
    out, ins, i, j = [], 0, n, m
    while i or j:
        if i and j and d[i][j] == d[i - 1][j - 1] + (r[i - 1] != h[j - 1]):
            out.append((r[i - 1], "ok" if r[i - 1] == h[j - 1] else "sub"))
            i, j = i - 1, j - 1
        elif i and d[i][j] == d[i - 1][j] + 1:
            out.append((r[i - 1], "del"))
            i -= 1
        else:
            ins += 1
            j -= 1
    return out[::-1], ins


def categorias(ref, terminos):
    """Categoría de cada palabra de referencia: 'nombre' (parte de un término de C05), 'numero', 'negacion' u 'otra'."""
    palabras = _normalizar(ref).split()
    cat = ["otra"] * len(palabras)
    for t in terminos:
        pt = _normalizar(t).split()
        for i in range(len(palabras) - len(pt) + 1):
            if palabras[i:i + len(pt)] == pt:
                cat[i:i + len(pt)] = ["nombre"] * len(pt)
    for i, p in enumerate(palabras):
        if cat[i] == "otra":
            if p in NEGACIONES:
                cat[i] = "negacion"
            elif p.isdigit() or p in NUMEROS:
                cat[i] = "numero"
    return cat


def resumir(pares, terminos):
    """pares: [(referencia, hipotesis)] → métricas globales y por categoría."""
    s = d = ins = total = 0
    por = {c: {"palabras": 0, "aciertos": 0} for c in ("nombre", "numero", "negacion", "otra")}
    por_frase = []
    for ref, hip in pares:
        alin, i_ = alinear(ref, hip)
        cats = categorias(ref, terminos)
        s_ = sum(e == "sub" for _, e in alin)
        d_ = sum(e == "del" for _, e in alin)
        s, d, ins, total = s + s_, d + d_, ins + i_, total + len(alin)
        por_frase.append((s_ + d_ + i_) / max(1, len(alin)))
        for (_, estado), c in zip(alin, cats):
            por[c]["palabras"] += 1
            por[c]["aciertos"] += estado == "ok"
    return {"frases": len(pares), "palabras": total, "sustituciones": s, "omisiones": d, "inserciones": ins,
            "wer_corpus": round((s + d + ins) / max(1, total), 4),
            "wer_por_frase": round(statistics.mean(por_frase), 4) if por_frase else 0.0,
            "categorias": {c: {**v, "acierto": round(v["aciertos"] / v["palabras"], 4) if v["palabras"] else None}
                           for c, v in por.items()}}


def huella_archivo(ruta, tope=64 * 2**20):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        h.update(f.read(tope))
    return h.hexdigest()[:16]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--motor", default="nemotron560-es")
    ap.add_argument("--particion", default="validacion", choices=("entrenamiento", "validacion", "evaluacion"))
    ap.add_argument("--salida", type=Path)
    args = ap.parse_args(argv)

    from benchmarks import benchmark_stt_corpus as b
    from benchmarks.particionar_corpus import actualizar_desde_corpus
    import csv
    registros, _ = actualizar_desde_corpus()
    elegidas = {r["archivo"] for r in registros if r["particion"] == args.particion}
    filas = [f for f in csv.DictReader(open(b.CORPUS / "corpus.csv", encoding="utf-8")) if f["archivo"] in elegidas]
    terminos = [t for t, _ in __import__("benchmarks.etiquetar_terminos", fromlist=["x"]).TERMINOS_PRIORITARIOS]
    config = b.config_agente()
    with contextlib.redirect_stdout(sys.stderr):
        motores = b.crear_motores([args.motor], config)
    stt = motores[args.motor]
    pares, tiempos = [], []
    for f in filas:
        with contextlib.redirect_stdout(sys.stderr):
            if isinstance(stt, b._NemotronStreaming):
                texto, dt = stt.transcribe(str(b.CORPUS / f["archivo"]))
            else:
                t0 = time.perf_counter()
                texto = stt.transcribe(str(b.CORPUS / f["archivo"])) or ""
                dt = time.perf_counter() - t0
        pares.append((f["texto"], texto))
        tiempos.append(dt)
    res = resumir(pares, terminos)
    try:
        import sherpa_onnx
        version_sherpa = getattr(sherpa_onnx, "__version__", "?")
    except ImportError:
        version_sherpa = "no instalado"
    modelo_dir = Path(b.NEMOTRON.format(args.motor.removeprefix("nemotron").partition("-")[0])) if args.motor.startswith("nemotron") else None
    meta = {"motor": args.motor, "particion": args.particion, "normalizacion": NORMALIZACION, "sherpa_onnx": version_sherpa,
            "modelo": modelo_dir.name if modelo_dir else None, "fecha": time.strftime("%Y-%m-%d %H:%M"),
            "latencia_media_s": round(statistics.mean(tiempos), 3) if tiempos else None}
    if modelo_dir and modelo_dir.is_dir():
        pesos = sorted(modelo_dir.glob("*.onnx"))
        meta["huellas_modelo"] = {p.name: huella_archivo(p) for p in pesos}
    informe = {"meta": meta, "resultado": res}
    print(json.dumps(informe, ensure_ascii=False, indent=1))
    if args.salida:
        args.salida.with_suffix(".json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
