"""Prueba local con los GGUF instalados. Solo usa loopback y ejemplos ficticios."""
import os
import sys
import time
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))


def main():
    os.chdir(RAIZ)
    os.environ["HF_HUB_OFFLINE"] = "1"
    from core.config import load_config
    from core.recursos import procesos, memoria
    from core.trabajos import nota_estructurada
    from llm import llamacpp
    from llm.router_fg import RouterFG
    from llm.contexto import preparar_llm
    from llm.prompts import PROMPT_CHARLA
    import agent
    cfg = dict(load_config(), llamacpp_puerto=18410, memoria_larga=False)
    assert cfg["llm_backend"] == "llamacpp"
    detectores = [agent.cargar_detector(cfg, agent.WAKE_WORD_MODEL, avisar=False) for _ in range(2)]
    agent.fast_tts.precalentar_cache(cfg)
    stt = agent.Transcriptor(cfg)
    stt.cargar()
    wav = next((RAIZ / "benchmarks/corpus").glob("*.wav"))
    (stt.nemotron or stt.parakeet).transcribe(wav)
    fin = agent.cargar_endpointer_vad(cfg, cfg["no_speech_timeout"])
    from audio.hablante import VerificadorVoz, leer_wav
    voz = VerificadorVoz(cfg["charla_modelo_voz"], cfg["charla_perfil_voz"])
    voz.parecido(*leer_wav(wav))
    router = RouterFG(cfg, cfg["router_gguf"], cfg["router_metricas"])
    pico, parar = [0, []], threading.Event()
    def medir():
        while not parar.wait(0.1):
            filas = procesos()
            total = sum(p["rss_mib"] for p in filas)
            if total > pico[0]:
                pico[:] = [total, filas]

    muestreo = threading.Thread(target=medir, daemon=True)
    muestreo.start()

    def muestra():
        filas = procesos()
        print({p["nombre"]: p["rss_mib"] for p in filas}, "MiB", round(sum(p["rss_mib"] for p in filas), 1))
        print("Máximo individual MiB", {p["nombre"]: memoria(p["pid"]).get("VmHWM") for p in filas})
    try:
        router.elegir("qué hora es")
        esquema, ejemplos, sistema = preparar_llm(cfg)
        principal = llamacpp.servidor(cfg)
        principal.chat(messages=[{"role":"system","content":sistema}, *ejemplos,
                                 {"role":"user","content":"Hola"}], tools=esquema, options={"num_predict":4})
        muestra()
        charla = llamacpp.servidor_charla(cfg)
        charla.chat(messages=[{"role":"system","content":PROMPT_CHARLA},
                              {"role":"user","content":"Hola"}], options={"num_predict":16})
        muestra()
        reserva = os.path.getsize(cfg["encargar_modelo"]) / 2**20 + 640
        if sum(p["rss_mib"] for p in procesos()) + reserva > cfg["ram_limite_mib"]:
            print("Sin margen simultáneo. Se descarga charla antes de probar Qwen.")
            charla.detener()
        srv = llamacpp.servidor_trabajador(cfg)
        for frase in ("por ahí que tienes que comprar leche", "no olvidar las dos llaves", "llamar a mi mamá"):
            t = time.monotonic()
            try:
                print(nota_estructurada(srv, "Recuérdame mañana " + frase, frase, "2026-12-15T09:00"))
            except ValueError:
                print("rechazo seguro")
            print("Tiempo de nota", round(time.monotonic()-t, 2))
            muestra()
    finally:
        parar.set()
        muestreo.join()
        print(f"Pico simultáneo cada 100 ms: {pico[0]:.1f} MiB", pico[1])
        router.detener()
        llamacpp.detener()


if __name__ == "__main__":
    main()
