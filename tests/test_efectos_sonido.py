"""Los efectos (ACK, «pensando») usan su propio stream y nunca se reproducen dos a la vez."""
import threading
import time
import types
import wave

import numpy as np

from audio import fast_tts


def test_efectos_serializados_y_sin_stream_global(tmp_path, monkeypatch):
    ruta = tmp_path / "beep.wav"
    with wave.open(str(ruta), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(np.zeros(1600, np.int16).tobytes())

    activos, maximo = [0], [0]
    candado = threading.Lock()

    class StreamFalso:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            with candado:
                activos[0] += 1
                maximo[0] = max(maximo[0], activos[0])
            return self

        def __exit__(self, *a):
            with candado:
                activos[0] -= 1

        def write(self, datos):
            time.sleep(0.05)

        def stop(self):
            pass

    def prohibido(*a, **k):
        raise AssertionError("sd.play/sd.wait comparten un stream global")

    monkeypatch.setattr(fast_tts.sd, "OutputStream", StreamFalso)
    monkeypatch.setattr(fast_tts.sd, "play", prohibido)
    monkeypatch.setattr(fast_tts.sd, "wait", prohibido)
    monkeypatch.setattr(fast_tts, "_get_output_rate_for", lambda sr, device=None: (sr, False))
    monkeypatch.setattr(fast_tts, "dispositivo_salida", lambda ctx: None)

    ctx = types.SimpleNamespace(config={})
    hilos = [threading.Thread(target=fast_tts.play_sound, args=(ctx, str(ruta))) for _ in range(4)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert maximo[0] == 1
