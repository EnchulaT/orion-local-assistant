"""Bus de audio: un solo flujo de micrófono que alimenta a varios consumidores.

El stream de sounddevice vive en un hilo propio. Cada bloque se convierte a 16 kHz mono float32,
se ensambla en frames de 512 muestras (32 ms) y se publica a todas las colas suscritas. Un
consumidor lento no bloquea el micrófono: si su cola está llena se descarta el frame más viejo.
"""
import collections
import queue
import threading

import numpy as np
import scipy.signal
import sounddevice as sd

BUS_RATE = 16000
FRAME_SAMPLES = 512


class FrameAssembler:
    """Acumula muestras y devuelve frames completos de FRAME_SAMPLES; el sobrante se guarda."""

    def __init__(self):
        self._sobrante = np.zeros(0, dtype=np.float32)

    def feed(self, muestras):
        datos = np.concatenate([self._sobrante, np.asarray(muestras, dtype=np.float32)])
        completos = len(datos) // FRAME_SAMPLES
        self._sobrante = datos[completos * FRAME_SAMPLES:]
        return [datos[i * FRAME_SAMPLES:(i + 1) * FRAME_SAMPLES] for i in range(completos)]


def _stream_sounddevice(device):
    """Fábrica por defecto: un InputStream mono float32 en el dispositivo indicado."""
    def fabrica(samplerate, blocksize, callback):
        return sd.InputStream(
            samplerate=samplerate, channels=1, dtype="float32",
            blocksize=blocksize, device=device, callback=callback)
    return fabrica


class AudioBus:
    def __init__(self, device=None, preferred_rate=None, ring_seconds=10.0, stream_factory=None):
        self.device = device
        self.preferred_rate = preferred_rate
        self.error = None
        self.descartados = 0
        self._stream_factory = stream_factory
        self._ring = collections.deque(maxlen=max(1, int(ring_seconds * BUS_RATE / FRAME_SAMPLES)))
        self._subs = []
        self._lock = threading.Lock()
        self._parar = threading.Event()
        self._listo = threading.Event()
        self._hilo = None
        self._rate = BUS_RATE
        self._in_q = queue.Queue(maxsize=200)

    # ----- arranque y parada -------------------------------------------------

    def start(self):
        """Abre el stream en un hilo propio. Devuelve False si no se pudo abrir (ver `.error`)."""
        try:
            self._rate = self._elegir_tasa()
        except Exception as exc:
            self.error = exc
            print(f"[AudioBus] No se pudo elegir la tasa del micrófono: {exc}", flush=True)
            return False
        self._hilo = threading.Thread(target=self._correr, name="AudioBus", daemon=True)
        self._hilo.start()
        if not self._listo.wait(timeout=2.0):
            self.error = self.error or TimeoutError("el micrófono no abrió en 2 s")
            self.stop()
            return False
        if self.error is not None:
            print(f"[AudioBus] Micrófono no disponible, se usa el camino anterior: {self.error}", flush=True)
            return False
        return True

    def stop(self):
        self._parar.set()
        if self._hilo is not None and self._hilo is not threading.current_thread():
            self._hilo.join(timeout=2.0)

    def _elegir_tasa(self):
        if self._stream_factory is not None:
            # Con fábrica inyectada (tests) no se consulta el hardware: se usa 16 kHz directo.
            return BUS_RATE
        try:
            sd.check_input_settings(device=self.device, samplerate=BUS_RATE, channels=1, dtype="float32")
            return BUS_RATE
        except Exception:
            from audio.fast_recorder import choose_input_samplerate_cached
            return int(choose_input_samplerate_cached(self.device, self.preferred_rate))

    def _correr(self):
        fabrica = self._stream_factory or _stream_sounddevice(self.device)
        blocksize = round(FRAME_SAMPLES * self._rate / BUS_RATE)
        try:
            with fabrica(samplerate=self._rate, blocksize=blocksize, callback=self._callback):
                self._listo.set()
                self._bucle_ensamblado()
        except Exception as exc:
            self.error = exc
            self._listo.set()

    def _callback(self, indata, frames, time_info, status):
        # Corre en el hilo de PortAudio: solo copia el bloque, sin procesarlo.
        try:
            self._in_q.put_nowait(np.array(indata[:, 0], dtype=np.float32, copy=True))
        except queue.Full:
            pass

    def _bucle_ensamblado(self):
        ensamblador = FrameAssembler()
        while not self._parar.is_set():
            try:
                bloque = self._in_q.get(timeout=0.1)
            except queue.Empty:
                continue
            if self._rate != BUS_RATE:
                bloque = self._remuestrear(bloque)
            for frame in ensamblador.feed(bloque):
                self._publish(frame)

    def _remuestrear(self, bloque):
        import math
        g = math.gcd(int(self._rate), BUS_RATE)
        resampled = scipy.signal.resample_poly(bloque, BUS_RATE // g, int(self._rate) // g)
        return np.clip(resampled, -1.0, 1.0).astype(np.float32)

    # ----- suscripciones -----------------------------------------------------

    def subscribe(self, maxsize=200, preroll_s=0.0):
        """Crea una cola de frames. Con `preroll_s` la llena con los últimos frames del anillo."""
        frames_preroll = round(preroll_s * BUS_RATE / FRAME_SAMPLES)
        # La cola debe caber el pre-roll completo; con maxsize pequeño no se amplía de más.
        q = queue.Queue(maxsize=max(maxsize, frames_preroll))
        with self._lock:
            if frames_preroll > 0:
                for frame in list(self._ring)[-frames_preroll:]:
                    q.put_nowait(frame)
            self._subs.append(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def _publish(self, frame):
        with self._lock:
            self._ring.append(frame)
            for q in self._subs:
                try:
                    q.put_nowait(frame)
                except queue.Full:
                    try:
                        q.get_nowait()
                    except queue.Empty:
                        pass
                    self.descartados += 1
                    q.put_nowait(frame)
