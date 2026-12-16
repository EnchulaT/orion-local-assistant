"""A08. Compara captura nativa a 48 kHz con remuestreo del bus contra conversión a 16 kHz.

Ejecutar desde la raíz con `./venv/bin/python -m benchmarks.remuestreo_orion`.
Con `--loopback` mide además la conversión real de PipeWire en un sumidero temporal.
"""
import argparse
import json
import os
import subprocess
import tempfile
import time

import numpy as np
from scipy.signal import correlate

from audio.bus import BUS_RATE, FRAME_SAMPLES, AudioBus, FrameAssembler

HZ_NATIVO = 48000
DURACION = 8.0
PAD = 0.512  # múltiplo de 32 ms para que los bloques no dejen sobrante al final
TONOS = ((440, 0.3), (1000, 0.2), (3000, 0.1))


def tono(rate, duracion=DURACION):
    """La misma señal analítica muestreada a `rate`."""
    t = np.arange(int(round(rate * duracion))) / rate
    señal = np.zeros(len(t), dtype=np.float32)
    for hz, amplitud in TONOS:
        señal += amplitud * np.sin(2 * np.pi * hz * t).astype(np.float32)
    return señal


def metricas(muestras, referencia, rate=BUS_RATE, frame_samples=FRAME_SAMPLES):
    """Error, duración y discontinuidades en bordes de frame contra la referencia."""
    if len(muestras) != len(referencia):
        raise ValueError(f"Longitudes distintas: {len(muestras)} != {len(referencia)}")
    error = muestras - referencia
    potencia = float(np.mean(referencia**2))
    error_potencia = float(np.mean(error**2))
    snr = None if error_potencia == 0 else float(10 * np.log10(potencia / error_potencia))
    saltos = np.abs(np.diff(muestras))
    n = len(muestras) // frame_samples
    bordes = np.arange(1, n) * frame_samples - 1
    borde = saltos[bordes]
    interior = np.delete(saltos, bordes)
    mascara_borde = np.zeros(len(error), dtype=bool)
    for indice in bordes:
        mascara_borde[max(0, indice - 4):indice + 5] = True
    return dict(
        muestras=len(muestras), duracion_s=len(muestras) / rate,
        snr_db=snr, error_max=float(np.max(np.abs(error))),
        error_rms=float(np.sqrt(error_potencia)),
        error_borde_rms=float(np.sqrt(np.mean(error[mascara_borde] ** 2))) if mascara_borde.any() else 0.0,
        error_interior_rms=float(np.sqrt(np.mean(error[~mascara_borde] ** 2))),
        salto_borde_max=float(borde.max()) if len(borde) else 0.0,
        salto_borde_medio=float(borde.mean()) if len(borde) else 0.0,
        salto_interior_medio=float(interior.mean()) if len(interior) else 0.0,
    )


def camino_16k(ideal):
    """Bloques de 512 muestras ya a 16 kHz: el bus no remuestrea."""
    ensamblador = FrameAssembler()
    frames = []
    inicio = time.process_time()
    for i in range(0, len(ideal), FRAME_SAMPLES):
        frames.extend(ensamblador.feed(ideal[i:i + FRAME_SAMPLES]))
    cpu = time.process_time() - inicio
    salida = np.concatenate(frames)
    return metricas(salida, ideal), cpu


def camino_48k(señal):
    """Bloques nativos de 1536 muestras a 48 kHz; el bus aplica resample_poly por bloque."""
    bus = AudioBus(stream_factory=lambda **kw: None)
    bus._rate = HZ_NATIVO
    bloque = round(FRAME_SAMPLES * HZ_NATIVO / BUS_RATE)
    ensamblador = FrameAssembler()
    frames = []
    inicio = time.process_time()
    for i in range(0, len(señal), bloque):
        frames.extend(ensamblador.feed(bus._remuestrear(señal[i:i + bloque])))
    cpu = time.process_time() - inicio
    salida = np.concatenate(frames)
    return salida, cpu


def medir():
    """Comparación sin micrófono: misma señal de 8 s en las dos rutas del bus."""
    ideal = tono(BUS_RATE)
    nativa = tono(HZ_NATIVO)
    m16, cpu16 = camino_16k(ideal)
    salida48, cpu48 = camino_48k(nativa)
    m48 = metricas(salida48, ideal)
    return {
        "16k": {**m16, "cpu_s": cpu16},
        "48k": {**m48, "cpu_s": cpu48},
    }


def _capturar(rate, sumidero, play):
    fmt_captura = ["--raw", "--format=float32le", f"--rate={rate}", "--channels=2", "--latency-msec=50"]
    fmt_play = ["--raw", "--format=float32le", "--rate=48000", "--channels=2", "--latency-msec=50"]
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = os.path.join(carpeta, f"cap-{rate}.raw")
        with open(ruta, "wb") as archivo:
            captura = subprocess.Popen(["parec", *fmt_captura, "-d", sumidero + ".monitor"], stdout=archivo)
            try:
                time.sleep(1.0)
                subprocess.run(["pacat", *fmt_play, "--volume=65536", "-d", sumidero], input=play,
                               timeout=20, check=True)
                time.sleep(1.0)
            finally:
                captura.terminate()
                try:
                    captura.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    captura.kill()
                    captura.wait()
        raw = np.fromfile(ruta, dtype="<f4")
    return raw.reshape(-1, 2)[:, 0].copy()


def _alinear(captura, referencia):
    if len(captura) < len(referencia):
        raise ValueError(f"Captura incompleta: {len(captura)} < {len(referencia)}")
    corr = correlate(captura, referencia, mode="valid", method="fft")
    inicio = int(np.argmax(np.abs(corr)))
    return captura[inicio:inicio + len(referencia)], inicio


def loopback():
    """Mide la conversión real de PipeWire con un sumidero nulo temporal."""
    sumidero = f"orion_a08_{os.getpid()}"
    modulo = subprocess.check_output(
        ["pactl", "load-module", "module-null-sink", f"sink_name={sumidero}",
         f"sink_properties=device.description={sumidero}"], text=True).strip()
    try:
        pad = int(round(HZ_NATIVO * PAD))
        referencia48 = np.concatenate([
            np.zeros(pad, np.float32), tono(HZ_NATIVO), np.zeros(pad, np.float32)])
        pad16 = int(round(BUS_RATE * PAD))
        referencia16 = np.concatenate([
            np.zeros(pad16, np.float32), tono(BUS_RATE), np.zeros(pad16, np.float32)])
        play = np.repeat(referencia48[:, None], 2, axis=1).astype("<f4").tobytes()
        cap48 = _capturar(48000, sumidero, play)
        cap16 = _capturar(16000, sumidero, play)
        y48, lag48 = _alinear(cap48, referencia48)
        y16, lag16 = _alinear(cap16, referencia16)
        nativo = metricas(y48, referencia48, rate=HZ_NATIVO,
                          frame_samples=round(FRAME_SAMPLES * HZ_NATIVO / BUS_RATE))
        convertido = metricas(y16, referencia16)
        bus = AudioBus(stream_factory=lambda **kw: None)
        bus._rate = HZ_NATIVO
        ensamblador = FrameAssembler()
        frames = []
        bloque = round(FRAME_SAMPLES * HZ_NATIVO / BUS_RATE)
        for i in range(0, len(y48), bloque):
            frames.extend(ensamblador.feed(bus._remuestrear(y48[i:i + bloque])))
        salida = np.concatenate(frames)
        # La referencia también tiene un número exacto de frames; si sobrara, se corta.
        bloqueado = metricas(salida[:len(referencia16)], referencia16[:len(salida)])
        return {
            "48k_nativo": {**nativo, "lag_muestras": lag48},
            "16k_convertido": {**convertido, "lag_muestras": lag16},
            "48k_bloque_a_16k": bloqueado,
        }
    finally:
        subprocess.run(["pactl", "unload-module", modulo], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description="A08: rutas de captura a 48 kHz y 16 kHz")
    parser.add_argument("--loopback", action="store_true", help="incluye la conversión real de PipeWire")
    args = parser.parse_args()
    resultado = {"sintetico": medir()}
    if args.loopback:
        resultado["loopback"] = loopback()
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
