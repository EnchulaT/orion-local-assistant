"""Auditoría de solo lectura del corpus de voz de referencia.

Cuenta los WAV, valida su formato (16 kHz, mono, int16), cruza las referencias de
`corpus.csv` con `frases.txt` y busca duplicados de audio y de texto. No escribe ni
modifica los archivos del corpus. El plan extendido (`orion.tsv`) y su reserva se
informan como conteos, sin copiar las frases.

Uso:
    ./venv/bin/python -m benchmarks.auditar_corpus
    ./venv/bin/python -m benchmarks.auditar_corpus --json
"""
import argparse
import csv
import hashlib
import json
import re
import wave
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_CORPUS = RAIZ / "benchmarks" / "corpus"
TIPOS = ("comando", "pregunta", "pausa", "tv")
ESPERADOS_POR_TIPO = {"comando": 20, "pregunta": 15, "pausa": 10, "tv": 5}
TOTAL_ESPERADO = 50
TASA_ESPERADA = 16000
_NOMBRE = re.compile(r"^(\d{3})_(comando|pregunta|pausa|tv)\.wav$")


def normalizar_referencia(texto):
    """El mismo texto que se espera para el WER: sin marcas de pausa y con espacios simples."""
    return re.sub(r"\s+", " ", (texto or "").replace("…", " ")).strip()


def _leer_frases(ruta):
    """Filas `tipo|texto` de frases.txt, o None si no existe."""
    if not ruta.exists():
        return None
    filas = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        tipo, sep, texto = linea.partition("|")
        filas.append((tipo.strip(), normalizar_referencia(texto)))
    return filas


def _leer_tsv(ruta):
    if not ruta.exists():
        return None
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _resumen_plan(ruta):
    filas = _leer_tsv(ruta)
    if filas is None:
        return None
    tipos = Counter((f.get("tipo") or "").strip() for f in filas)
    return {"total": len(filas), "por_tipo": dict(sorted(tipos.items()))}


def _huellas(frames):
    return hashlib.sha256(frames).hexdigest()


def auditar_corpus(directorio=DIR_CORPUS, total_esperado=TOTAL_ESPERADO, tipos_esperados=None):
    """Informe del corpus. `ok` solo depende de la calidad de lo existente, no del plan extendido."""
    directorio = Path(directorio)
    if tipos_esperados is None:
        tipos_esperados = ESPERADOS_POR_TIPO if total_esperado == TOTAL_ESPERADO else {}
    ruta_csv, ruta_frases = directorio / "corpus.csv", directorio / "frases.txt"
    errores, advertencias = [], []
    filas, duplicados_csv = [], []
    if not ruta_csv.exists():
        errores.append("falta corpus.csv")
    else:
        with open(ruta_csv, encoding="utf-8", newline="") as f:
            lector = csv.DictReader(f)
            if not {"archivo", "texto", "tipo"} <= set(lector.fieldnames or ()):
                errores.append("corpus.csv no tiene las columnas archivo, texto y tipo")
            for n, fila in enumerate(lector, start=2):
                if not fila.get("archivo") or not (fila.get("texto") or "").strip() or not fila.get("tipo"):
                    errores.append(f"corpus.csv línea {n}: fila incompleta")
                    continue
                if fila["archivo"] in {f["archivo"] for f in filas}:
                    duplicados_csv.append(fila["archivo"])
                filas.append(fila)
    if duplicados_csv:
        errores.append(f"corpus.csv repite archivos: {sorted(set(duplicados_csv))}")

    wavs = sorted(directorio.glob("*.wav"))
    nombres_wav = {p.name for p in wavs}
    por_archivo = {f["archivo"]: f for f in filas}
    faltantes = sorted(set(por_archivo) - nombres_wav)
    sobrantes = sorted(nombres_wav - set(por_archivo))
    if faltantes:
        errores.append(f"referencias sin WAV: {faltantes}")
    if sobrantes:
        errores.append(f"WAV sin referencia en corpus.csv: {sobrantes}")

    tasas, canales, anchos, por_tipo = Counter(), Counter(), Counter(), Counter()
    ilegibles, formato_invalido, tipo_no_coincide = [], [], []
    duracion_total, duraciones = 0.0, []
    huellas_pcm, huellas_bytes = defaultdict(list), defaultdict(list)
    for wav in wavs:
        try:
            with wave.open(str(wav), "rb") as w:
                can, ancho, tasa, cuadros = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
                pcm = w.readframes(cuadros)
        except (wave.Error, OSError, EOFError) as e:
            ilegibles.append({"archivo": wav.name, "error": type(e).__name__})
            continue
        tasa = tasa or 0
        tasas[str(tasa)] += 1
        canales[str(can)] += 1
        anchos[str(ancho)] += 1
        duracion = cuadros / tasa if tasa else 0.0
        duraciones.append(duracion)
        duracion_total += duracion
        huellas_pcm[_huellas(pcm)].append(wav.name)
        huellas_bytes[_huellas(wav.read_bytes())].append(wav.name)
        fila = por_archivo.get(wav.name)
        if fila is not None:
            por_tipo[fila["tipo"]] += 1
        m = _NOMBRE.match(wav.name)
        if not m:
            formato_invalido.append(wav.name)
        elif fila is not None and m.group(2) != fila["tipo"]:
            tipo_no_coincide.append(wav.name)

    if ilegibles:
        errores.append(f"{len(ilegibles)} WAV ilegibles")
    if formato_invalido:
        errores.append(f"nombres fuera de NNN_tipo.wav: {formato_invalido}")
    if tipo_no_coincide:
        errores.append(f"tipo del nombre distinto al de corpus.csv: {tipo_no_coincide}")
    if tasas and set(tasas) != {str(TASA_ESPERADA)}:
        errores.append(f"tasas de muestreo distintas de {TASA_ESPERADA}: {dict(tasas)}")
    if canales and set(canales) != {"1"}:
        errores.append(f"canales distintos de mono: {dict(canales)}")
    if anchos and set(anchos) != {"2"}:
        errores.append(f"ancho de muestra distinto de int16: {dict(anchos)}")
    if total_esperado != len(por_archivo):
        errores.append(f"se esperaban {total_esperado} audios y corpus.csv tiene {len(por_archivo)}")
    for tipo, esperado in tipos_esperados.items():
        if por_tipo.get(tipo, 0) != esperado:
            errores.append(f"tipo {tipo}: se esperaban {esperado} y hay {por_tipo.get(tipo, 0)}")

    frases = _leer_frases(ruta_frases)
    referencias_distintas = []
    if frases is None:
        advertencias.append("no está frases.txt; no se pudieron cotejar las referencias originales")
    else:
        filas_ordenadas = sorted(filas, key=lambda f: f["archivo"])
        if len(filas_ordenadas) != len(frases):
            errores.append(f"frases.txt tiene {len(frases)} frases y corpus.csv {len(filas_ordenadas)} referencias")
        for fila, (tipo, texto) in zip(filas_ordenadas, frases):
            if fila["tipo"] != tipo or normalizar_referencia(fila["texto"]) != texto:
                referencias_distintas.append(fila["archivo"])
        if referencias_distintas:
            errores.append(f"referencias distintas de frases.txt: {referencias_distintas}")

    repetidas = defaultdict(list)
    for fila in filas:
        repetidas[normalizar_referencia(fila["texto"])].append(fila["archivo"])
    grupos_repetidos = [sorted(v) for v in repetidas.values() if len(v) > 1]
    if grupos_repetidos:
        advertencias.append(f"{len(grupos_repetidos)} referencias se repiten entre tipos ("
                            f"{sum(len(g) - 1 for g in grupos_repetidos)} repeticiones)")

    duplicados_pcm = [sorted(v) for v in huellas_pcm.values() if len(v) > 1]
    duplicados_bytes = [sorted(v) for v in huellas_bytes.values() if len(v) > 1]
    if duplicados_pcm:
        errores.append(f"{len(duplicados_pcm)} contenidos de audio repetidos")
    if duplicados_bytes:
        errores.append(f"{len(duplicados_bytes)} archivos idénticos byte a byte")

    plan = _resumen_plan(directorio / "orion.tsv")
    reserva = _resumen_plan(directorio / "orion_reserva.tsv")
    plan_primero = _leer_tsv(directorio / "orion.tsv")
    coincide_plan = None
    if plan_primero is not None:
        norm_plan = [normalizar_referencia(f.get("texto", "")) for f in plan_primero[:len(filas)]]
        norm_csv = [normalizar_referencia(f["texto"]) for f in sorted(filas, key=lambda f: f["archivo"])]
        coincide_plan = norm_plan == norm_csv
        if not coincide_plan:
            advertencias.append("las primeras 50 referencias de orion.tsv no coinciden con el corpus")
    if plan is not None:
        plan["con_audio"] = len(filas)
        plan["pendientes"] = max(0, plan["total"] - len(filas))
    return {
        "ok": not errores,
        "directorio": str(directorio),
        "archivos_wav": len(wavs),
        "referencias_csv": len(filas),
        "legibles": len(wavs) - len(ilegibles),
        "ilegibles": ilegibles,
        "faltantes": faltantes,
        "sobrantes": sobrantes,
        "tasas": dict(sorted(tasas.items())),
        "canales": dict(sorted(canales.items())),
        "anchos_muestra": dict(sorted(anchos.items())),
        "duracion_total_s": round(duracion_total, 2),
        "duracion_min_s": round(min(duraciones), 2) if duraciones else None,
        "duracion_max_s": round(max(duraciones), 2) if duraciones else None,
        "por_tipo": dict(sorted(por_tipo.items())),
        "referencias_distintas": referencias_distintas,
        "referencias_repetidas": {"grupos": len(grupos_repetidos), "repeticiones": sum(
            len(g) - 1 for g in grupos_repetidos), "detalle": grupos_repetidos},
        "huellas_audio_duplicadas": duplicados_pcm,
        "archivos_byte_duplicados": duplicados_bytes,
        "orion": plan,
        "orion_reserva": reserva,
        "orion_coincide_con_corpus": coincide_plan,
        "errores": errores,
        "advertencias": advertencias,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Audita el corpus de voz sin modificar sus archivos.")
    ap.add_argument("--directorio", default=str(DIR_CORPUS))
    ap.add_argument("--json", action="store_true", help="salida JSON completa")
    ap.add_argument("--total", type=int, default=TOTAL_ESPERADO,
                    help="cantidad de WAV esperada (50 = corpus base; con las tomas espontáneas pasa el total real)")
    args = ap.parse_args(argv)
    informe = auditar_corpus(args.directorio, total_esperado=args.total)
    if args.json:
        print(json.dumps(informe, ensure_ascii=False, indent=2))
    else:
        print(f"Corpus: {informe['directorio']}")
        print(f"WAV: {informe['archivos_wav']} (legibles {informe['legibles']}); "
              f"referencias en corpus.csv: {informe['referencias_csv']}")
        print(f"Formato: {informe['tasas']} Hz, canales {informe['canales']}, "
              f"ancho {informe['anchos_muestra']}; duración {informe['duracion_total_s']} s "
              f"(min {informe['duracion_min_s']}, max {informe['duracion_max_s']})")
        print(f"Tipos: {informe['por_tipo']}")
        print(f"Referencias repetidas: {informe['referencias_repetidas']['grupos']} grupos; "
              f"duplicados de audio: {len(informe['huellas_audio_duplicadas'])}")
        if informe["orion"]:
            o = informe["orion"]
            print(f"Plan Orión: {o['total']} casos, {o['con_audio']} con audio, "
                  f"{o['pendientes']} pendientes; coincide la secuencia inicial: "
                  f"{informe['orion_coincide_con_corpus']}")
        if informe["orion_reserva"]:
            print(f"Reserva Orión: {informe['orion_reserva']['total']} casos de texto")
        for e in informe["errores"]:
            print(f"ERROR: {e}")
        for a in informe["advertencias"]:
            print(f"AVISO: {a}")
        print("RESULTADO:", "OK" if informe["ok"] else "CON DISCREPANCIAS")
    return 0 if informe["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
