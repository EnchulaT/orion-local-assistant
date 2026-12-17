#!/usr/bin/env python3
"""R14/A09: ¿cada ruta de salida abre y mantiene un stream de PortAudio? Escribe SILENCIO (nada audible, no toca el
volumen ni la configuración) y anota a qué sink de PipeWire se conectó cada ruta mientras sonaba.

    ./venv/bin/python scripts/probar_rutas_salida.py [etiqueta]    → logs/rutas_salida_<etiqueta>.json
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

RUTAS = [None, "pulse", "default", "pipewire", "Audio Interno Estéreo analógico", "BMO Echo Cancel Sink"]


def sink_inputs():
    s = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, text=True).stdout
    destinos = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout.split("\n")
    mapa = {l.split("\t")[0]: l.split("\t")[1] for l in destinos if "\t" in l}
    return [mapa.get(l.split(":")[1].strip(), "?") for l in s.splitlines() if l.strip().startswith("Sink:")]


def probar(ruta, seg=2.0):
    r = {"ruta": ruta, "abre": False, "subdesbordes": 0, "sink": None, "error": None}
    estado = []
    try:
        with sd.OutputStream(samplerate=22050, channels=1, dtype="float32", device=ruta, latency="high") as s:
            r["abre"] = True
            hilo = threading.Thread(target=lambda: [time.sleep(seg / 2), r.__setitem__("sink", sink_inputs())])
            hilo.start()
            t0 = time.time()
            while time.time() - t0 < seg:
                if s.write(np.zeros(2205, dtype="float32")):
                    r["subdesbordes"] += 1
            hilo.join()
    except Exception as exc:
        r["error"] = f"{type(exc).__name__}: {str(exc)[:100]}"
    return r


if __name__ == "__main__":
    etiqueta = sys.argv[1] if len(sys.argv) > 1 else "base"
    datos = {"etiqueta": etiqueta, "cuando": time.strftime("%F %T"), "rutas": [probar(r) for r in RUTAS]}
    for r in datos["rutas"]:
        print(r)
    Path("logs").mkdir(exist_ok=True)
    Path(f"logs/rutas_salida_{etiqueta}.json").write_text(json.dumps(datos, indent=1, ensure_ascii=False))
