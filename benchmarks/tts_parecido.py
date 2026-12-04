"""Parecido de cada muestra de TTS con la huella media de BMO (WeSpeaker, como voz_bmo/calidad.py).

Uso: ./venv/bin/python benchmarks/tts_parecido.py <carpeta de .wav>. Clips reales de BMO: 0,85–0,95.
Necesita voz_bmo/datos/ (frases aprobadas); la huella media se guarda en models/tts/centroide_bmo.npy."""
import glob, json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '.')
from voz_bmo.extraer_bmo import REVISION, Huella
from voz_bmo.preparar import CLIPS16, SR_VAD, leer_audio
cache = Path('models/tts/centroide_bmo.npy')
huella = Huella()
if cache.exists():
    c = np.load(cache)
else:
    rev = json.loads(REVISION.read_text(encoding='utf-8'))
    ok = [k for k, r in rev.items() if r['estado'] == 'ok' and (CLIPS16 / f'{k}.wav').exists()]
    c = np.mean([huella(leer_audio(CLIPS16 / f'{k}.wav', SR_VAD)) for k in ok], axis=0)
    c /= np.linalg.norm(c); cache.parent.mkdir(parents=True, exist_ok=True); np.save(cache, c)
tot = {}
for f in sorted(glob.glob(f'{sys.argv[1]}/*.wav')):
    nombre = Path(f).stem
    motor = nombre[2:] if nombre[0].isdigit() else nombre
    s = float(huella(leer_audio(Path(f), SR_VAD)) @ c); tot.setdefault(motor, []).append(s)
for k, v in tot.items():
    print(f'{k:28} parecido a BMO {np.mean(v):.3f}  ({", ".join(f"{x:.2f}" for x in v)})')
