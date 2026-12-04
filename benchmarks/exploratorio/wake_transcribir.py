# EXPLORATORIO (2026-12-02): código de investigación del wake word, no es producción.
# Usaba rutas del directorio temporal de la sesión (variable S); ajústalas antes de reusarlo.
import sys, json, os
RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")); sys.path.insert(0, RAIZ); os.chdir(RAIZ)
from audio.stt_whisper import WhisperSTT
from benchmarks.evaluar_wakeword import clips, DIR_WAKE
cfg = json.load(open("config.json", encoding="utf-8"))
stt = WhisperSTT(cfg); stt.start_server()
out = {}
for var in ("hey_bmo", "bmo", "oye_bmo"):
    for c in clips(DIR_WAKE/"positivos"/var):
        out[f"{var}/{c.name}"] = stt.transcribe(str(c), prompt_override="") or ""
stt.stop_server()
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
