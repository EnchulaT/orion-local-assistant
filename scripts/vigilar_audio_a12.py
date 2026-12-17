#!/usr/bin/env python3
"""R14/A11–A12: vigila el AudioBus real mientras haces la sesión de audio y deja un registro por minuto.

No guarda audio: solo contadores y niveles. Mientras corre, escribe una línea en la terminal y pulsa Enter:
    c  → oí un corte/estática      e  → oí eco        n <texto> → nota libre (p. ej. «cambié a auriculares»)
    q  → terminar

    ./venv/bin/python scripts/vigilar_audio_a12.py --etiqueta altavoz [--minutos 60] [--dispositivo pulse]
Registro: logs/a12_<etiqueta>.jsonl (una línea por minuto y por evento) y resumen al final.
"""
import argparse
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from audio.bus import AudioBus          # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--etiqueta", required=True)
    ap.add_argument("--minutos", type=float, default=60.0)
    ap.add_argument("--dispositivo", default=None, help="p. ej. pulse (con aec_enabled) o vacío = predeterminado")
    args = ap.parse_args()
    ruta = Path("logs") / f"a12_{args.etiqueta}.jsonl"
    ruta.parent.mkdir(exist_ok=True)
    salida = open(ruta, "a", encoding="utf-8")
    t0 = time.time()

    def registrar(**d):
        d.update(t=round(time.time() - t0, 1), hora=time.strftime("%T"))
        salida.write(json.dumps(d, ensure_ascii=False) + "\n")
        salida.flush()

    bus = AudioBus(device=args.dispositivo)
    if not bus.start():
        print("No abre el micrófono:", bus.error)
        registrar(evento="no_abre", error=str(bus.error))
        return 1
    q = bus.subscribe(maxsize=2000)
    eventos = {"c": 0, "e": 0}
    fin = threading.Event()

    def teclado():
        for linea in sys.stdin:
            linea = linea.strip()
            if linea == "q":
                fin.set()
                return
            if linea in eventos:
                eventos[linea] += 1
                registrar(evento={"c": "corte_oido", "e": "eco_oido"}[linea])
                print("  anotado.", flush=True)
            elif linea.startswith("n "):
                registrar(evento="nota", texto=linea[2:])
    threading.Thread(target=teclado, daemon=True).start()
    print(f"Vigilando {args.minutos:g} min en «{args.etiqueta}». c = corte, e = eco, n <texto> = nota, q = terminar.", flush=True)
    registrar(evento="inicio", dispositivo=args.dispositivo)
    acum, ultimo_estado, minuto = [], bus.estado, time.time()
    ant = {"recup": 0, "desb": 0, "desc": 0, "ent": 0}
    while not fin.is_set() and time.time() - t0 < args.minutos * 60:
        try:
            acum.append(q.get(timeout=0.5))
        except Exception:
            pass
        if bus.estado != ultimo_estado:
            registrar(evento="estado", de=ultimo_estado, a=bus.estado, error=str(bus.error) if bus.error else None)
            print(f"  [{time.strftime('%T')}] bus: {ultimo_estado} → {bus.estado}", flush=True)
            ultimo_estado = bus.estado
        if time.time() - minuto >= 60:
            minuto = time.time()
            x = np.concatenate(acum) if acum else np.zeros(1, dtype=np.float32)
            acum.clear()
            ahora = {"recup": bus.recuperaciones, "desb": bus.desbordamientos_entrada,
                     "desc": bus.descartados, "ent": bus.bloques_entrada_descartados}
            registrar(evento="minuto", estado=bus.estado, rms=round(float(np.sqrt((x ** 2).mean())), 5),
                      pico=round(float(np.abs(x).max()), 4), segundos_capturados=round(len(x) / 16000, 1),
                      **{k: ahora[k] - ant[k] for k in ahora})
            ant = ahora
    bus.stop()
    resumen = dict(evento="fin", minutos=round((time.time() - t0) / 60, 1), recuperaciones=bus.recuperaciones,
                   desbordamientos=bus.desbordamientos_entrada, descartados=bus.descartados,
                   bloques_entrada_descartados=bus.bloques_entrada_descartados, estado_final=bus.estado,
                   cortes_oidos=eventos["c"], ecos_oidos=eventos["e"])
    registrar(**resumen)
    print(json.dumps(resumen, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
