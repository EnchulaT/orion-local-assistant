import threading
import time

import numpy as np

from audio.barge_in import BargeInWatcher
from audio.bus import AudioBus, FRAME_SAMPLES
from core.state import BotStates
from core.turnos import BargeInDecider


class Ctx:
    exiting = False
    tts_gain = 1.0

    def __init__(self, estado):
        self.current_state = estado
        self.motivos = []

    def interrumpir(self, motivo):
        self.motivos.append(motivo)


class ModeloFalso:
    def audio_reciente(self, segundos=2.0):
        return np.zeros(int(segundos * 16000), np.int16)


class FeederFalso:
    """Dispara en el frame número `en` (o nunca)."""

    def __init__(self, en=None):
        self.n, self.en = 0, en
        self.oww_model = ModeloFalso()
        self.ultimo_puntaje = 0.97

    def feed(self, frame, *, minimo=0.0):
        self.n += 1
        return self.n == self.en and self.ultimo_puntaje >= minimo

    def reset(self):
        self.n = 0


def correr(estado, feeder, carpeta="", frames=3):
    bus = AudioBus(stream_factory=lambda **k: None)
    ctx = Ctx(estado)
    w = BargeInWatcher(ctx, bus, "solo_wakeword", None, feeder, BargeInDecider(2, 4, 50),
                       carpeta_activaciones=carpeta)
    w.start()
    time.sleep(0.05)
    for _ in range(frames):
        bus._publish(np.zeros(FRAME_SAMPLES, np.float32))
    time.sleep(0.25)
    w.stop()
    return ctx, w, bus


def test_wake_word_mientras_habla_interrumpe_y_guarda(tmp_path):
    ctx, w, bus = correr(BotStates.SPEAKING, FeederFalso(en=2), carpeta=str(tmp_path / "barge"))
    assert ctx.motivos == ["wakeword"] and w.evento.is_set() and w.motivo == "wakeword"
    assert len(list((tmp_path / "barge").glob("*.wav"))) == 1
    assert bus._subs == []


def test_fuera_de_speaking_no_hace_nada():
    ctx, w, _ = correr(BotStates.IDLE, FeederFalso(en=1))
    assert ctx.motivos == [] and not w.evento.is_set()


def test_umbral_adicional_solo_mientras_habla():
    for estado, valor, esperado in [(BotStates.SPEAKING, 0.916, False),
                                    (BotStates.SPEAKING, 0.97, True),
                                    (BotStates.THINKING, 0.916, True)]:
        feeder = FeederFalso(en=1)
        feeder.ultimo_puntaje = valor
        watcher = BargeInWatcher(Ctx(estado), None, "solo_wakeword", None, feeder,
                                 BargeInDecider(2, 4, 50), umbral_hablando=0.96)
        watcher._procesar(None)
        assert watcher.evento.is_set() == esperado
