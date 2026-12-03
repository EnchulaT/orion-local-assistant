#!/usr/bin/env python3
"""Prueba exploratoria de LFM3-Audio-2B voz a voz con llama-server (`/v1/realtime`).

Abre UNA sesión (como haría BMO), le pone el system prompt y los tools reales del agente, y le manda
frases del corpus al ritmo real (como si se estuvieran diciendo). Por turno mide, desde que acaba el
audio: primer texto, primer audio, llamada a tool y fin de la respuesta. Guarda lo que dice en
`models/voces_prueba/lfm3/` (fuera de git) para escucharlo.

Antes, en otra terminal:
    ./llama.cpp/build/bin/llama-server -m models/lfm3-audio/LFM3-Audio-2B-Q8_0.gguf \\
        -mm models/lfm3-audio/mmproj-LFM3-Audio-2B-Q8_0.gguf --port 8180

Uso:
    ./venv/bin/python benchmarks/exploratorio/lfm3_realtime.py
    ./venv/bin/python benchmarks/exploratorio/lfm3_realtime.py --sin-tools 021_pregunta.wav
"""
import argparse
import base64
import contextlib
import csv
import importlib.util
import json
import queue
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np
import websocket

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
CORPUS = RAIZ / "benchmarks" / "corpus"
SALIDA = RAIZ / "models" / "voces_prueba" / "lfm3"
FRASES = ["001_comando.wav", "008_comando.wav", "011_comando.wav", "021_pregunta.wav",
          "028_pregunta.wav", "042_pausa.wav"]


def cargar_agente():
    spec = importlib.util.spec_from_file_location("agent", RAIZ / "agent.py")
    agente = importlib.util.module_from_spec(spec)
    sys.modules["agent"] = agente
    with contextlib.redirect_stdout(sys.stderr):
        spec.loader.exec_module(agente)
    return agente


def tools_realtime(tools_ollama):
    """De {"type":"function","function":{...}} (Ollama) al formato plano de /v1/realtime."""
    return [{"type": "function", **t["function"]} for t in tools_ollama if "function" in t]


class Sesion:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=600)
        self.eventos = queue.Queue()
        threading.Thread(target=self._leer, daemon=True).start()

    def _leer(self):
        while True:
            try:
                msg = self.ws.recv()
            except Exception as e:
                msg, motivo = "", e
            else:
                motivo = "frame vacío"
            if not msg:
                print(f"  [ws cerrado: {motivo}]", file=sys.stderr, flush=True)
                self.eventos.put((time.perf_counter(), {"type": "_cerrado"}))
                return
            self.eventos.put((time.perf_counter(), json.loads(msg)))

    def enviar(self, **evento):
        self.ws.send(json.dumps(evento))

    def esperar(self, tipo):
        while True:
            t, ev = self.eventos.get()
            if ev["type"] == "error":
                raise RuntimeError(ev)
            if ev["type"] in (tipo, "_cerrado"):
                return t, ev


def leer_pcm16(ruta, rate):
    with wave.open(str(ruta), "rb") as wf:
        sr = wf.getframerate()
        datos = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).reshape(-1, wf.getnchannels())[:, 0]
    if sr != rate:
        raise SystemExit(f"{ruta}: {sr} Hz y el modelo pide {rate} Hz (no se remuestrea aquí)")
    return datos


def respuesta(sesion, t0):
    """Lee una respuesta hasta response.done. Devuelve métricas, texto, audio y llamadas a tools."""
    m = {"texto_s": None, "audio_s": None, "tool_s": None}
    texto, audio, llamadas = [], [], []
    while True:
        t, ev = sesion.eventos.get()
        tipo = ev["type"]
        if tipo == "response.output_text.delta":
            m["texto_s"] = m["texto_s"] or t - t0
            texto.append(ev.get("delta", ""))
        elif tipo == "response.output_audio.delta":
            m["audio_s"] = m["audio_s"] or t - t0
            audio.append(base64.b64decode(ev["delta"]))
        elif tipo == "response.function_call_arguments.done":
            m["tool_s"] = m["tool_s"] or t - t0
            llamadas.append(ev)
        elif tipo == "response.output_item.done" and ev.get("item", {}).get("type") == "function_call":
            llamadas.append(ev["item"])
        elif tipo == "error":
            print(f"  [error] {ev}", flush=True)
            break
        elif tipo in ("response.done", "_cerrado"):
            break
    m["fin_s"] = time.perf_counter() - t0
    return m, "".join(texto), b"".join(audio), llamadas


def guardar_wav(ruta, pcm, rate):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(ruta), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("frases", nargs="*", default=FRASES)
    p.add_argument("--url", default="ws://127.0.0.1:8180/v1/realtime")
    p.add_argument("--sin-tools", action="store_true")
    p.add_argument("--prompt", choices=("bmo", "bmo-es", "corto"), default="bmo",
                   help="bmo = system prompt real del agente; bmo-es = el mismo con una orden de hablar "
                        "en español al inicio; corto = una línea")
    p.add_argument("--sin-ritmo", action="store_true", help="mandar el audio de golpe")
    args = p.parse_args()

    agente = cargar_agente()
    tools = [] if args.sin_tools else tools_realtime(agente.TOOLS)
    if args.prompt.startswith("bmo"):
        instrucciones = agente.build_system_prompt(agente.TOOLS if tools else [])
        if args.prompt == "bmo-es":
            instrucciones = ("IMPORTANTE: el usuario habla español colombiano. Responde SIEMPRE en "
                             "español, nunca en inglés. Si sabes la respuesta, dila directamente; "
                             "no digas que vas a buscar sin llamar a search_web.\n\n" + instrucciones)
    else:
        instrucciones = ("Eres BMO, un asistente de voz amable. Responde en español, en una o dos "
                         "frases cortas.")
    textos = {r["archivo"]: r["texto"] for r in csv.DictReader(open(CORPUS / "corpus.csv", encoding="utf-8"))}

    sesion = Sesion(args.url)
    _, creada = sesion.esperar("session.created")
    fmt = creada["session"].get("audio", {})
    rate_in = fmt.get("input", {}).get("format", {}).get("rate", 16000)
    rate_out = fmt.get("output", {}).get("format", {}).get("rate", 24000)
    print(f"entrada {rate_in} Hz, salida {rate_out} Hz; tools={len(tools)}; "
          f"prompt={len(instrucciones)} caracteres", flush=True)
    cambios = {"instructions": instrucciones, "output_modalities": ["text", "audio"]}
    if tools:
        cambios["tools"] = tools
    if rate_in != 16000:
        cambios["audio"] = {"input": {"format": {"rate": 16000}}}
        rate_in = 16000
    sesion.enviar(type="session.update", session=cambios)
    sesion.esperar("session.updated")

    print("| frase | dicho | 1.er texto (s) | 1.er audio (s) | tool (s) | fin (s) | respuesta |")
    print("|---|---|---|---|---|---|---|")
    for nombre in args.frases:
        pcm = leer_pcm16(CORPUS / nombre, rate_in)
        trozo = rate_in // 10  # 100 ms
        for i in range(0, len(pcm), trozo):
            sesion.enviar(type="input_audio_buffer.append",
                          audio=base64.b64encode(pcm[i:i + trozo].tobytes()).decode())
            if not args.sin_ritmo:
                time.sleep(trozo / rate_in)
        t0 = time.perf_counter()
        sesion.enviar(type="input_audio_buffer.commit")
        sesion.enviar(type="response.create")
        m, texto, audio, llamadas = respuesta(sesion, t0)
        resumen = texto.strip().replace("\n", " ")
        if llamadas:
            nombres = [f"{c.get('name')}({c.get('arguments')})" for c in llamadas if c.get("name")]
            resumen = f"TOOL {', '.join(dict.fromkeys(nombres))} {resumen}".strip()
            for c in llamadas:
                if c.get("call_id"):
                    sesion.enviar(type="conversation.item.create", item={
                        "type": "function_call_output", "call_id": c["call_id"], "output": "Hecho."})
                    break
            t1 = time.perf_counter()
            sesion.enviar(type="response.create")
            m2, texto2, audio2, _ = respuesta(sesion, t1)
            audio += audio2
            resumen += f" → «{texto2.strip()}» (+{m2['fin_s']:.2f} s)"
        if audio:
            guardar_wav(SALIDA / f"{Path(nombre).stem}_{args.prompt}{'' if tools else '_sintools'}.wav",
                        audio, rate_out)
        f = lambda v: "—" if v is None else f"{v:.2f}"  # noqa: E731
        print(f"| {nombre} | {textos.get(nombre, '')} | {f(m['texto_s'])} | {f(m['audio_s'])} | "
              f"{f(m['tool_s'])} | {f(m['fin_s'])} | {resumen[:160]} |", flush=True)
    sesion.ws.close()


if __name__ == "__main__":
    main()
