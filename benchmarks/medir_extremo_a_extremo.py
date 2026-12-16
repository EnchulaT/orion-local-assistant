#!/usr/bin/env python3
"""E06: memoria, CPU y latencias de un turno completo, en frío y en caliente (p50, p95 y máximo).

Cadena medida, sin micrófono, parlante, interfaz ni ejecutar herramientas:
  WAV del corpus → STT → atajo o router («orden», hasta el primer audio de una respuesta fija)
  WAV del corpus → STT → modelo de charla con un mensaje de E03 («charla», hasta el primer audio)

Frío = proceso y llama-server nuevos (la caché de disco del sistema no se vacía: requiere root).
Caliente = turnos siguientes en el mismo proceso. No incluye la espera de fin de turno ni la latencia
del dispositivo de audio. El STT se mide sobre el WAV entero: en vivo Nemotron adelanta trabajo.

Uso (con Orión cerrado): ./venv/bin/python benchmarks/medir_extremo_a_extremo.py --frios 5 --turnos 30
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from benchmarks.latency_report import _percentil
from core.recursos import procesos
from core.text_split import dividir_para_tts

RESPUESTA_ORDEN = "Listo, ya quedó."
PUERTO = 8290          # aparte del 8190 del agente
CAMPOS = [("carga_ms", "Carga de motores"), ("stt_ms", "STT"), ("decision_ms", "Atajo o router"),
          ("orden_total_ms", "Orden: fin del audio → primer audio"), ("llm_frase_ms", "Charla: primera frase"),
          ("tts_ms", "TTS: primer pedazo"), ("charla_total_ms", "Charla: fin del audio → primer audio"),
          ("cpu_s", "CPU por turno, con la respuesta entera (s·núcleo)")]


def resumen(valores):
    ordenados = sorted(valores)
    if not ordenados:
        return {"n": 0, "p50": None, "p95": None, "max": None}
    return {"n": len(ordenados), "p50": _percentil(ordenados, 0.5), "p95": _percentil(ordenados, 0.95),
            "max": ordenados[-1]}


def hay_fragmento(texto, min_palabras):
    """¿Ya hay algo que el agente mandaría al TTS?"""
    return bool(dividir_para_tts(texto, True, min_palabras)[0])


def _tabla(turnos):
    filas = ["| Medida | n | p50 | p95 | máx |", "|---|---|---|---|---|"]
    for campo, nombre in CAMPOS:
        r = resumen([t[campo] for t in turnos if campo in t])
        if r["n"]:
            fmt = "{:.2f}" if campo == "cpu_s" else "{:.0f}"
            filas.append(f"| {nombre} | {r['n']} | " + " | ".join(fmt.format(r[k]) for k in ("p50", "p95", "max")) + " |")
    return filas


def a_markdown(datos):
    rutas = {}
    for t in datos["frio"] + datos["caliente"]:
        rutas[t["ruta"]] = rutas.get(t["ruta"], 0) + 1
    salida = ["# E06 · Turno completo: latencia, CPU y memoria", "", datos["entorno"], "",
              "Tiempos en ms. Con n < 20 el p95 coincide con el máximo.", "",
              "## Frío", "", *_tabla(datos["frio"]), "", "## Caliente", "", *_tabla(datos["caliente"]), "",
              f"Rutas de las órdenes: {rutas}", "",
              "## Memoria del conjunto (RSS máximo, MiB)", "",
              f"Máximo simultáneo: **{datos['memoria_max_mib']:.0f} MiB**", "",
              "| Proceso | máx |", "|---|---|"]
    salida += [f"| {n} | {v:.0f} |" for n, v in sorted(datos["por_proceso"].items(), key=lambda p: -p[1])]
    salida += ["", "No incluye la ventana de la interfaz. El RSS cuenta páginas compartidas en cada proceso."]
    return "\n".join(salida) + "\n"


class Vigia(threading.Thread):
    """Muestrea el RSS del proceso y sus llama-server cada 100 ms."""

    def __init__(self):
        super().__init__(daemon=True)
        self.maximo, self.por_proceso, self._fin = 0.0, {}, threading.Event()

    def muestrear(self):
        filas = procesos()
        self.maximo = max(self.maximo, sum(f["rss_mib"] for f in filas))
        for f in filas:
            self.por_proceso[f["nombre"]] = max(self.por_proceso.get(f["nombre"], 0), f["rss_mib"])

    def run(self):
        while not self._fin.wait(0.1):
            self.muestrear()

    def parar(self):
        self._fin.set()
        self.join()


def cpu_segundos():
    total = 0
    for fila in procesos():
        try:
            campos = Path(f"/proc/{fila['pid']}/stat").read_text().rsplit(")", 1)[1].split()
            total += int(campos[11]) + int(campos[12])        # utime + stime
        except (OSError, ValueError, IndexError):
            continue
    return total / os.sysconf("SC_CLK_TCK")


def _ms(desde):
    return (time.perf_counter() - desde) * 1000


def cargar(cache_dir):
    """Todo lo que el agente deja residente, con los servidores en puertos propios."""
    os.chdir(RAIZ)
    os.environ["HF_HUB_OFFLINE"] = "1"
    import agent
    import tools
    from audio import tts_phonon
    from audio.hablante import VerificadorVoz
    from llm import llamacpp
    from llm.contexto import preparar_llm
    from llm.opciones import OLLAMA_OPTIONS_CHAT
    from llm.prompts import PROMPT_CHARLA
    from llm.router_fg import RouterFG

    cfg = {**agent.CURRENT_CONFIG, "llamacpp_puerto": PUERTO, "llamacpp_cache_dir": str(cache_dir)}
    if cfg["llm_backend"] != "llamacpp" or cfg["tts_motor"] != "phonon":
        sys.exit("E06 mide la configuración llamacpp + phonon; ajusta config o el medidor.")
    lista, few_shot, sistema = preparar_llm(cfg)
    detectores = [agent.cargar_detector(cfg, agent.WAKE_WORD_MODEL, avisar=False)
                  for _ in range(2 if cfg["barge_in"] != "off" else 1)]
    stt = agent.Transcriptor(cfg)
    stt.cargar()
    llamacpp.servidor(cfg).calentar(sistema, few_shot, lista)
    charla = llamacpp.servidor_charla(cfg)
    charla.chat(messages=[{"role": "system", "content": PROMPT_CHARLA}, {"role": "user", "content": "Hola"}],
                options={"num_predict": 1})                  # mismo calentamiento que agent.py
    router = RouterFG(cfg, cfg["router_gguf"], cfg["router_metricas"])
    router.elegir("hola")
    tts_phonon.sintetizar(cfg, "Hola.")
    residentes = (detectores, agent.cargar_endpointer_vad(cfg, cfg["no_speech_timeout"]),
                  VerificadorVoz(cfg["charla_modelo_voz"], cfg["charla_perfil_voz"]))

    def voz(texto):
        t0 = time.perf_counter()
        pedazos, _ = tts_phonon.stream(cfg, texto)
        ms = _ms(t0)
        for _pedazo in pedazos:
            pass
        return ms

    def turno(wav, mensaje):
        cpu0 = cpu_segundos()
        t0 = time.perf_counter()
        texto = (stt.nemotron or stt.parakeet).transcribe(str(wav))
        r = {"stt_ms": _ms(t0)}
        t1 = time.perf_counter()
        if tools.match_shortcut(texto, cfg):
            r["ruta"] = "atajo"
        else:
            r["ruta"] = "router: tool" if router.elegir(texto)[0] else "router: sin tool"
        r["decision_ms"] = _ms(t1)
        r["orden_total_ms"] = r["stt_ms"] + r["decision_ms"] + voz(RESPUESTA_ORDEN)
        t2 = time.perf_counter()
        buf, frase = "", None
        for chunk in charla.chat(messages=[{"role": "system", "content": PROMPT_CHARLA},
                                           {"role": "user", "content": mensaje}],
                                 stream=True, options=OLLAMA_OPTIONS_CHAT):
            buf += chunk["message"].get("content") or ""
            if frase is None and hay_fragmento(buf, cfg["tts_first_chunk_words"]):
                frase = (_ms(t2), dividir_para_tts(buf, True, cfg["tts_first_chunk_words"])[0][0])
        ms_frase, dicho = frase or (_ms(t2), buf or RESPUESTA_ORDEN)
        r["llm_frase_ms"], r["tts_ms"] = ms_frase, voz(dicho)
        r["charla_total_ms"] = r["stt_ms"] + r["llm_frase_ms"] + r["tts_ms"]
        r["cpu_s"] = cpu_segundos() - cpu0
        return r

    def cerrar():
        router.detener()
        llamacpp.detener()
        residentes[0].clear()

    return turno, cerrar


def entradas():
    wavs = sorted((RAIZ / "benchmarks/corpus").glob("*.wav"))
    dialogos = json.loads((RAIZ / "benchmarks/corpus/charla_evaluacion.json").read_text())["dialogos"]
    mensajes = [[h["texto"] for h in d["historial"] if h["rol"] == "usuario"][-1] for d in dialogos]
    if not wavs or not mensajes:
        sys.exit("Faltan los WAV del corpus o los diálogos de E03.")
    return wavs, mensajes


def medir_proceso(cache_dir, n, desfase):
    """Carga todo y hace 1 + n turnos: el primero es el frío, el resto van en caliente."""
    wavs, mensajes = entradas()
    vigia = Vigia()
    vigia.start()
    t0 = time.perf_counter()
    turno, cerrar = cargar(cache_dir)
    carga = _ms(t0)
    try:
        turnos = [turno(wavs[(desfase + i) % len(wavs)], mensajes[(desfase + i) % len(mensajes)])
                  for i in range(1 + n)]
        vigia.muestrear()
    finally:
        vigia.parar()
        cerrar()
    turnos[0]["carga_ms"] = carga
    return {"turnos": turnos, "memoria_max_mib": vigia.maximo, "por_proceso": vigia.por_proceso}


def en_subproceso(cache_dir, n, desfase):
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        subprocess.run([sys.executable, __file__, "--hijo", f.name, "--cache", str(cache_dir),
                        "--turnos", str(n), "--desfase", str(desfase)], check=True, stdout=sys.stderr)
        return json.loads(Path(f.name).read_text())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frios", type=int, default=5)
    ap.add_argument("--turnos", type=int, default=30, help="turnos en caliente")
    ap.add_argument("--salida", default=str(RAIZ / "benchmarks/results/extremo_a_extremo.md"))
    ap.add_argument("--hijo", help=argparse.SUPPRESS)
    ap.add_argument("--cache", help=argparse.SUPPRESS)
    ap.add_argument("--desfase", type=int, default=0, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.hijo:
        Path(args.hijo).write_text(json.dumps(medir_proceso(args.cache, args.turnos, args.desfase)))
        return
    with tempfile.TemporaryDirectory() as cache:
        en_subproceso(cache, 0, 0)          # crea la caché del prompt; no se cuenta
        pasadas = [en_subproceso(cache, 0, i) for i in range(args.frios - 1)]
        pasadas.append(en_subproceso(cache, args.turnos, args.frios - 1))
    nombres = {n for p in pasadas for n in p["por_proceso"]}
    carga1, carga5, _ = os.getloadavg()
    datos = {
        "frio": [p["turnos"][0] for p in pasadas],
        "caliente": pasadas[-1]["turnos"][1:],
        "memoria_max_mib": max(p["memoria_max_mib"] for p in pasadas),
        "por_proceso": {n: max(p["por_proceso"].get(n, 0) for p in pasadas) for n in nombres},
        "entorno": f"{time.strftime('%Y-%m-%d %H:%M')} · {os.cpu_count()} hilos · carga al terminar "
                   f"{carga1:.1f} (1 min), {carga5:.1f} (5 min)",
    }
    Path(args.salida).write_text(a_markdown(datos))
    print(Path(args.salida).read_text())


if __name__ == "__main__":
    main()
