"""Wake word sobre el bus de audio: `detect_wake_word_or_ptt_bus` recibe frames de 512 muestras de
`audio.bus.AudioBus` y los pasa por `WakeWordFeeder` (bloques de 80 ms para openWakeWord). También
atiende el PTT (Enter en la terminal, o el atajo) y la salida limpia si stdin se cierra.
"""
import queue
import select
import sys
from collections import deque

import numpy as np

from audio.wakeword_head import guardar_activacion
from core.state import BotStates
from core.turnos import pico

WAKE_CHUNK = 1280  # 80 ms a 16 kHz, tamaño que espera openWakeWord


def _puntaje_supera(oww_model, chunk_int16, threshold, vol=None):
    """Alimenta el modelo con un fragmento y dice si algún modelo supera el umbral."""
    oww_model.predict(chunk_int16)
    for mdl in oww_model.prediction_buffer.keys():
        score = list(oww_model.prediction_buffer[mdl])[-1]
        if score > 0.1 and vol is not None:
            print(f"\r[Oww] Score: {score:.3f} | Vol: {vol}   ", end="", flush=True)
        if score > getattr(oww_model, "umbrales", {}).get(mdl, threshold):   # umbral por cabeza
            return True
    return False


def _ultimo_puntaje(oww_model):
    """Devuelve (modelo, puntaje) del último valor de cada modelo, para mensajes y guardado."""
    return [(mdl, list(oww_model.prediction_buffer[mdl])[-1]) for mdl in oww_model.prediction_buffer.keys()]


class WakeWordFeeder:
    """Acumula frames del bus en fragmentos de 1280 y les pasa el modelo cuando toca.

    Con modelo normal solo se consulta si el fragmento tiene volumen (> 200); la cabeza personal
    (`sin_compuerta = True`) recibe todos los fragmentos.

    `pico_min` (0 = apagado): ignora el disparo si en los últimos 2 s el pico no llega a ese
    nivel. La cabeza reconoce «bmo» sin importar el volumen, así que también dispara con voces
    lejanas (TV, otra habitación) cuyo turno luego no se entiende. Los positivos de
    entrenamiento tienen pico ≥ 0,071; las activaciones lejanas, 0,008–0,07.
    """

    VENTANA_PICO = 25  # fragmentos de 80 ms = 2 s, lo mismo que se guarda por activación

    def __init__(self, oww_model, threshold, pico_min=0.0):
        self.oww_model = oww_model
        self.threshold = threshold
        self.pico_min = float(pico_min or 0.0)
        self.ultimo_puntaje = 0.0
        self.disparo = {}
        self.ultimo_pico = 0.0
        self._acumulador = np.zeros(0, dtype=np.int16)
        self._picos = deque(maxlen=self.VENTANA_PICO)

    def feed(self, frame, *, minimo=0.0):
        muestras = np.clip(np.asarray(frame, np.float32) * 32767, -32768, 32767).astype(np.int16)
        self._acumulador = np.concatenate([self._acumulador, muestras])
        while len(self._acumulador) >= WAKE_CHUNK:
            chunk = self._acumulador[:WAKE_CHUNK]
            self._acumulador = self._acumulador[WAKE_CHUNK:]
            vol = int(np.max(np.abs(chunk)))
            self._picos.append(pico(chunk) / 32767.0)
            if vol > 200 or getattr(self.oww_model, "sin_compuerta", False):
                if _puntaje_supera(self.oww_model, chunk, self.threshold, vol):
                    puntos = dict(_ultimo_puntaje(self.oww_model))
                    umbrales = getattr(self.oww_model, "umbrales", {})
                    ganadoras = [n for n, valor in puntos.items()
                                 if valor > umbrales.get(n, self.threshold) and valor >= minimo]
                    if not ganadoras:
                        # Seguir acumulando evidencia sin reiniciar el detector mientras habla.
                        continue
                    self.ultimo_puntaje = max(puntos[n] for n in ganadoras)
                    self.disparo = {"activas": ganadoras, "puntajes": {n: round(float(v), 4) for n, v in puntos.items()}}
                    self.ultimo_pico = max(self._picos)
                    self.oww_model.reset()
                    self._acumulador = np.zeros(0, dtype=np.int16)
                    if self.ultimo_pico < self.pico_min:
                        print(f"\n[WAKE] Ignorada (puntaje {self.ultimo_puntaje:.2f}): muy baja, pico "
                              f"{self.ultimo_pico:.3f} < {self.pico_min:.3f} (¿voz lejana o TV?).", flush=True)
                        return False
                    return True
        return False

    def reset(self):
        self._acumulador = np.zeros(0, dtype=np.int16)
        self._picos.clear()


def _preparar_contexto(modelo, historia):
    """Llena la ventana inicial sin usar picos ni disparos del turno anterior."""
    cantidad = modelo.calentamiento * WAKE_CHUNK
    if not cantidad:
        return
    audio = np.zeros(cantidad, np.float32)
    if historia:
        previo = np.concatenate(historia)[-cantidad:]
        audio[-len(previo):] = previo
    for bloque in np.clip(audio * 32767, -32768, 32767).astype(np.int16).reshape(-1, WAKE_CHUNK):
        modelo.predict(bloque)


def detect_wake_word_or_ptt_bus(ctx, bus, feeder, carpeta_activaciones=""):
    """Espera el wake word (en los frames del `AudioBus`) o el PTT. Devuelve "WAKE", "PTT", "CLI" o "EXIT".
    """
    ctx.set_state(BotStates.IDLE, "Esperando...")
    ctx.ptt_event.clear()

    if ctx.oww_model:
        ctx.oww_model.reset()

    if ctx.oww_model is None:
        ctx.ptt_event.wait()
        ctx.ptt_event.clear()
        return "PTT"

    if feeder is not None:   # sin modelo de wake word: solo PTT
        feeder.reset()
    stdin_is_tty = _stdin_es_tty()
    orion = getattr(ctx.oww_model, "nombre", None) == "orion"
    if orion:
        q, historia = bus.subscribe_with_history(ctx.oww_model.calentamiento * WAKE_CHUNK)
    else:
        q = bus.subscribe(preroll_s=0)
    try:
        if orion:
            _preparar_contexto(ctx.oww_model, historia)
        while True:
            if ctx.exiting:
                return "EXIT"
            if ctx.ptt_event.is_set():
                ctx.ptt_event.clear()
                return "PTT"
            if stdin_is_tty:
                rlist, _, _ = select.select([sys.stdin], [], [], 0.001)
                if rlist:
                    sys.stdin.readline()
                    return "CLI"
            try:
                frame = q.get(timeout=0.1)
            except queue.Empty:
                continue
            if feeder is not None and feeder.feed(frame):
                print(f"\n[WAKE] Triggered with score: {feeder.ultimo_puntaje:.2f} {feeder.disparo}", flush=True)
                if carpeta_activaciones:
                    try:
                        ruta = guardar_activacion(ctx.oww_model, carpeta_activaciones, feeder.ultimo_puntaje)
                        if ruta:
                            print(f"[WAKE] Activación guardada en {ruta}", flush=True)
                    except Exception as e:
                        print(f"[WAKE] No se pudo guardar la activación: {e}", flush=True)
                return "WAKE"
    finally:
        bus.unsubscribe(q)


def _stdin_es_tty():
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False
