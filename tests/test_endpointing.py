import numpy as np
from audio.endpointing import EnergyEndpointer, FIN, SIN_VOZ, HABLANDO
CFG = {"silence_threshold": 0.01, "silence_duration": 0.32, "noise_calibration_seconds": 0.064}
def f(v): return np.full(512, v, np.float32)

def test_voz_y_silencio_cierra_turno():
    e = EnergyEndpointer(CFG, no_speech_timeout=1.0)
    estados = [e.feed(f(0.0)) for _ in range(2)] + [e.feed(f(0.2)) for _ in range(5)] + [e.feed(f(0.0)) for _ in range(10)]
    assert FIN in estados and e.primer_voz == 2 and e.ultima_voz == 6
    assert estados.index(FIN) == 6 + 10        # 10 frames de silencio = 320 ms

def test_sin_voz_por_timeout():
    e = EnergyEndpointer(CFG, no_speech_timeout=1.0)
    estados = [e.feed(f(0.0)) for _ in range(40)]
    assert SIN_VOZ in estados and e.primer_voz is None   # 2 de calibración + 32 sin voz (1,0 s)
