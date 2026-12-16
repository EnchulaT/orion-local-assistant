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

from audio.wakeword_head import guardar_activacion
from core.state import BotStates

MODOS_VOZ = ("audifonos", "parlantes")


class BargeInWatcher:
    def __init__(self, ctx, bus, modo, vad, wake_feeder, decider, carpeta_activaciones="",
                 umbral_hablando=0.0):
        self.ctx = ctx
        self.bus = bus
        self.modo = modo
        self.umbral_hablando = float(umbral_hablando)
        self.vad = vad
        self.wake_feeder = wake_feeder
        self.decider = decider
        self.evento = threading.Event()
        # Por qué se interrumpió la última vez: "wakeword" o "voz" (decide el pre-roll).
        self.motivo = None
        # Audio de cada activación por wake word (para revisar falsas y reentrenar). "" = no guardar.
        self.carpeta_activaciones = carpeta_activaciones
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

        minimo = self.umbral_hablando if self.ctx.current_state == BotStates.SPEAKING else 0.0
        if self.wake_feeder is not None and self.wake_feeder.feed(frame, minimo=minimo):
            self.motivo = "wakeword"
            self._guardar_activacion()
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

    def _guardar_activacion(self):
        if not self.carpeta_activaciones:
            return
        try:
            ruta = guardar_activacion(self.wake_feeder.oww_model, self.carpeta_activaciones,
                                      self.wake_feeder.ultimo_puntaje)
            if ruta:
                print(f"[BARGE-IN] Activación guardada en {ruta}", flush=True)
        except Exception as e:
            print(f"[BARGE-IN] No se pudo guardar la activación: {e}", flush=True)

    def _reiniciar(self):
        self.decider.reset()
        if self.wake_feeder is not None:
            self.wake_feeder.reset()
        if self.vad is not None:
            self.vad.reset()
