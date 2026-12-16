"""Resumen de turnos locales a partir del nombre del log de inicio, sin mostrar textos."""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.permisos import WEB


def resumen(filas, desde, hasta):
    rutas = defaultdict(list)
    estados = defaultdict(int)
    rss = []
    for fila in filas:
        if not desde <= datetime.fromisoformat(fila["fecha"]) <= hasta:
            continue
        estados[fila["estado"]] += 1
        rss.append(fila["rss_mib"])
        ms = fila["ms"]
        if "fin_habla" in ms and "tts_primer_audio" in ms:
            web = any(a.get("nombre") in WEB for a in fila.get("acciones", []))
            ruta = "web" if web else fila["ruta"]
            rutas[ruta].append(ms["tts_primer_audio"] - ms["fin_habla"])
    print(f"Turnos {len(rss)}, con latencia de voz {sum(map(len, rutas.values()))}")
    print(dict(estados))
    if rss:
        print(f"RSS al cierre de turnos (MiB) inicial {rss[0]}, máximo {max(rss)}, final {rss[-1]}")
    for ruta, tiempos in rutas.items():
        print(f"{ruta} n={len(tiempos)} mediana {median(tiempos)} ms, máximo {max(tiempos)} ms")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("log", type=Path, help="logs/bmo-AAAAMMDD-HHMMSS.log")
    ap.add_argument("--turnos", type=Path, default=Path("logs/orion/turnos.jsonl"))
    args = ap.parse_args()
    desde = datetime.strptime(args.log.stem, "bmo-%Y%m%d-%H%M%S").astimezone()
    hasta = datetime.fromtimestamp(args.log.stat().st_mtime).astimezone()
    with args.turnos.open("rb") as archivo:
        resumen((json.loads(linea) for linea in archivo if linea.endswith(b"\n")), desde, hasta)


if __name__ == "__main__":
    main()
