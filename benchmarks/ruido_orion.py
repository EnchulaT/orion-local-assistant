"""A06. Ejecutar desde la raíz con venv/bin/python -m benchmarks.ruido_orion.

A07 reutiliza la misma medición: `--sin-aec` apaga solo aec_enabled en el proceso de la prueba.
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.signal import correlate

from cara.control import ruta_socket

HZ = 48000
SEGUNDOS = 8


def pista():
    t = np.arange(HZ // 2) / HZ
    tono = 0.10 * np.sin(2 * np.pi * 440 * t)
    rampa = np.linspace(0, 1, HZ // 100)
    tono[:len(rampa)] *= rampa
    tono[-len(rampa):] *= rampa[::-1]
    return np.tile(np.r_[tono, np.zeros(HZ // 2)], SEGUNDOS).astype("<f4")


def metricas(muestras, referencia):
    # Buscar el inicio solo donde cabe la pista completa, con resolución de 1 ms.
    def envolvente(x):
        n = len(x) // 48
        return np.abs(x[:48*n]).reshape(n, 48).mean(axis=1)
    if len(muestras) < len(referencia):
        raise ValueError(f"Captura incompleta: {len(muestras)} < {len(referencia)} muestras")
    inicio = int(np.argmax(correlate(envolvente(muestras), envolvente(referencia), mode="valid"))) * 48
    tramos = muestras[inicio:inicio + len(referencia)].reshape(SEGUNDOS, HZ)
    pausas = tramos[:, int(.55*HZ):int(.95*HZ)]
    tonos = tramos[:, int(.05*HZ):int(.45*HZ)].reshape(SEGUNDOS, 40, 480)
    rms = np.sqrt(np.mean(tonos**2, axis=2))
    nivel = float(np.median(rms))
    if nivel < 1e-5:
        raise ValueError("No se detectó el tono en el monitor")
    # Una caída continua dentro del tono cuenta una vez. Excluir sus bordes y las pausas.
    bajo = rms < nivel * .1
    eventos = int(np.sum(bajo[:, 0]) + np.sum(bajo[:, 1:] & ~bajo[:, :-1]))
    return dict(rms_pausas=float(np.sqrt(np.mean(pausas**2))), pico_pausas=float(np.max(abs(pausas))),
                pico_total=float(np.max(abs(tramos))), cortes=eventos, cortes_por_min=eventos*60/SEGUNDOS)


def medir(estado, destino):
    print(f"[A06] Escucha: {estado}", flush=True)
    ref = pista()
    formato = ["--raw", "--format=float32le", "--rate=48000", "--channels=1", "--latency-msec=50"]
    with subprocess.Popen(["parec", *formato, "-d", destino + ".monitor"], stdout=subprocess.PIPE) as captura:
        with ThreadPoolExecutor(1) as lector:
            datos = lector.submit(captura.stdout.read)
            try:
                time.sleep(1.5)
                subprocess.run(["pacat", *formato, "--volume=65536", "-d", destino], input=ref.tobytes(),
                               timeout=15, check=True)
                time.sleep(1.0)
            finally:
                captura.terminate()
    resultado = metricas(np.frombuffer(datos.result(), dtype="<f4"), ref)
    print("[A06]", estado, json.dumps(resultado), flush=True)


def config_con_aec(config, sin_aec):
    """Copia de la configuración con solo aec_enabled apagado cuando sin_aec es verdadero."""
    return {**config, "aec_enabled": False} if sin_aec else config


def ejecutar(sin_aec=False):
    with socket.socket(socket.AF_UNIX) as s:
        if s.connect_ex(str(ruta_socket())) == 0:
            raise SystemExit("Orión ya está abierto. La referencia requiere Orión cerrado.")
    destino = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
    print("[A06] Destino", destino, "AEC", "apagada" if sin_aec else "encendida", flush=True)
    for opcion in ("get-sink-volume", "get-sink-mute"):
        subprocess.run(["pactl", opcion, destino], check=True)
    medir("cerrado", destino)

    import tkinter as tk
    import agent
    agent.CURRENT_CONFIG.update(config_con_aec(agent.CURRENT_CONFIG, sin_aec))
    agent.preparar()
    raiz = tk.Tk()
    app = agent.BotGUI(raiz)
    errores = []

    def comparar():
        try:
            limite = time.monotonic() + 150
            while app.current_state != agent.BotStates.IDLE or app.audio_bus is None:
                if time.monotonic() > limite:
                    raise TimeoutError("Orión no llegó al estado de espera")
                time.sleep(.1)
            bus = app.audio_bus

            def contadores():
                return np.array([bus.desbordamientos_entrada, bus.bloques_entrada_descartados, bus.descartados])

            def pasada(estado):
                antes = contadores()
                medir(estado, destino)
                print("[A06] Eventos del bus en la ventana de captura", estado, contadores() - antes, flush=True)

            pasada("espera")
            if agent.CURRENT_CONFIG["llm_backend"] != "llamacpp":
                raise RuntimeError("La carga de referencia requiere llama.cpp local")
            fin = threading.Event()

            def carga():
                servidor = agent.llamacpp.servidor(agent.CURRENT_CONFIG)
                vueltas = 0
                while not fin.is_set():
                    servidor.chat(messages=[{"role": "user", "content": "Enumera los meses en español."}],
                                  options={"num_predict": 32})
                    vueltas += 1
                return vueltas

            with ThreadPoolExecutor(1) as trabajador:
                resultado = trabajador.submit(carga)
                try:
                    pasada("activo")
                finally:
                    fin.set()
                print("[A06] Inferencias completadas", resultado.result(), flush=True)
        except Exception as exc:
            errores.append(exc)
        finally:
            raiz.after(0, app.safe_exit)

    raiz.after(100, lambda: threading.Thread(target=comparar, daemon=True).start())
    raiz.mainloop()
    if errores:
        raise errores[0]


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    ejecutar(sin_aec="--sin-aec" in sys.argv[1:])
