"""Vigilante de barge-in: escucha el AudioBus mientras BMO habla y decide si se le interrumpe.

Dos formas de interrumpir:
- Wake word («bmo») mientras BMO habla o piensa: en cualquier modo menos "off".
- Voz sostenida (solo "audifonos" y "parlantes"): el decisor de turnos (core/turnos.py) baja el
  volumen de BMO al detectar voz y, si la voz se sostiene, lo interrumpe; si no, lo restaura.

Fuera de SPEAKING/THINKING el vigilante no procesa audio: descarta el frame y reinicia sus
detectores, para que lo que se diga en otro estado no cuente como interrupción.
"""
import queue
import threading

from core.state import BotStates

MODOS_VOZ = ("audifonos", "parlantes")


class BargeInWatcher:
    def __init__(self, ctx, bus, modo, vad, wake_feeder, decider):
        self.ctx = ctx
        self.bus = bus
        self.modo = modo
        self.vad = vad
        self.wake_feeder = wake_feeder
        self.decider = decider
        self.evento = threading.Event()
        # Por qué se interrumpió la última vez: "wakeword" o "voz" (decide el pre-roll).
        self.motivo = None
        self._parar = threading.Event()
        self._hilo = None
        self._q = None

    def start(self):
        if self.modo == "off" or self._hilo is not None:
            return
        self._q = self.bus.subscribe(maxsize=100, preroll_s=0)
        self._hilo = threading.Thread(target=self._correr, name="BargeIn", daemon=True)
        self._hilo.start()

    def stop(self):
        self._parar.set()
        if self._hilo is not None and self._hilo is not threading.current_thread():
            self._hilo.join(timeout=2.0)

    def _correr(self):
        try:
            while not self._parar.is_set() and not self.ctx.exiting:
                try:
                    frame = self._q.get(timeout=0.1)
                except queue.Empty:
                    continue
                self._procesar(frame)
        finally:
            self.bus.unsubscribe(self._q)

    def _procesar(self, frame):
        if self.ctx.current_state not in (BotStates.SPEAKING, BotStates.THINKING):
            self._reiniciar()
            return

        if self.wake_feeder is not None and self.wake_feeder.feed(frame):
            self.motivo = "wakeword"
            self.ctx.interrumpir("wakeword")
            self.evento.set()
            return

        if self.modo not in MODOS_VOZ or self.vad is None:
            return
        accion = self.decider.feed(self.vad.is_speech(frame))
        if accion == "bajar":
            self.ctx.tts_gain = 0.3
        elif accion == "restaurar":
            self.ctx.tts_gain = 1.0
        elif accion == "confirmar":
            self.motivo = "voz"
            self.ctx.interrumpir("voz")
            self.evento.set()

    def _reiniciar(self):
        self.decider.reset()
        if self.wake_feeder is not None:
            self.wake_feeder.reset()
        if self.vad is not None:
            self.vad.reset()
