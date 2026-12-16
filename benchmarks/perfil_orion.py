"""Perfil incremental sin abrir micrófono, interfaz, red ni agenda personal."""
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from core.recursos import memoria


def main():
    os.chdir(RAIZ)
    os.environ["HF_HUB_OFFLINE"] = "1"
    anterior = 0
    inicio = time.perf_counter()

    def medir(etapa):
        nonlocal anterior, inicio
        datos = memoria(os.getpid())
        rss = datos["VmRSS"]
        print(f"{etapa:26} {rss:7.1f} MiB  {rss-anterior:+7.1f} MiB  "
              f"pico {datos['VmHWM']:7.1f}  {time.perf_counter()-inicio:6.2f} s", flush=True)
        anterior, inicio = rss, time.perf_counter()

    medir("Python")
    import agent
    cfg = agent.CURRENT_CONFIG
    medir("import agent")
    detectores = [agent.cargar_detector(cfg, agent.WAKE_WORD_MODEL, avisar=False)]
    medir("wake word")
    if cfg["barge_in"] != "off":
        detectores.append(agent.cargar_detector(cfg, agent.WAKE_WORD_MODEL, avisar=False))
        medir("wake interrupciones")
    if cfg["tts_motor"] == "phonon":
        from audio.tts_phonon import sintetizar
        sintetizar(cfg, "Hola.")
    else:
        agent.fast_tts._sintetizar(cfg, "Hola.")
    medir(cfg["tts_motor"])
    agent.fast_tts.precalentar_cache(cfg)
    medir("caché de voz")
    stt = agent.Transcriptor(cfg)
    stt.cargar()
    medir("carga STT")
    archivo = next((RAIZ / "benchmarks/corpus").glob("*.wav"), None)
    if archivo:
        (stt.nemotron or stt.parakeet).transcribe(archivo)
        medir("inferencia STT")
    fin = agent.cargar_endpointer_vad(cfg, cfg["no_speech_timeout"])
    medir("VAD + Smart Turn")
    from audio.hablante import VerificadorVoz, leer_wav
    voz = VerificadorVoz(cfg["charla_modelo_voz"], cfg["charla_perfil_voz"])
    if archivo:
        voz.parecido(*leer_wav(archivo))
    medir("verificador de voz")


if __name__ == "__main__":
    main()
