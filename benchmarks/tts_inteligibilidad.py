"""WER de cada muestra de TTS transcrita con whisper (¿se entiende? ¿se corta?).

Uso: ./venv/bin/python benchmarks/tts_inteligibilidad.py <carpeta con N_motor.wav> [benchmarks/tts_frases.txt]
La N del nombre es la línea de la frase (1 = primera)."""
import contextlib, glob, io, re, sys, wave
sys.path.insert(0, '.')
from core.config import load_config
from audio.stt_whisper import WhisperSTT
from benchmarks.metricas import calcular_wer
carpeta = sys.argv[1]
frases = open(sys.argv[2] if len(sys.argv) > 2 else 'benchmarks/tts_frases.txt').read().splitlines()
c = dict(load_config(), whisper_server_port=8181, stt_initial_prompt="Bimo, Cali.")
s = WhisperSTT(c)
with contextlib.redirect_stdout(io.StringIO()):
    s.start_server()
n = lambda t: re.sub(r'[^\w\s]', '', t.lower()).replace('bmo', 'bimo')
tot = {}
for f in sorted(glob.glob(f'{carpeta}/[0-9]_*.wav')):
    nombre = f.split('/')[-1]; i = int(nombre[0]); motor = nombre[2:-4]
    with contextlib.closing(wave.open(f)) as w:
        d = w.getnframes() / w.getframerate()
    with contextlib.redirect_stdout(io.StringIO()):
        t = s.transcribe(f)
    e = calcular_wer(n(frases[i - 1]), n(t)); tot.setdefault(motor, []).append(e)
    print(f'{i} {motor:28} {d:4.1f}s WER {e:.2f}  «{t}»', flush=True)
s.stop_server()
for k, v in tot.items():
    print(f'{k:28} WER medio {sum(v)/len(v):.2f}')
