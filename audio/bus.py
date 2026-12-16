"""Bus de audio: un solo flujo de micrófono que alimenta a varios consumidores.

El stream de sounddevice vive en un hilo propio. Cada bloque se convierte a 16 kHz mono float32,
se ensambla en frames de 512 muestras (32 ms) y se publica a todas las colas suscritas. Un
consumidor lento no bloquea el micrófono: si su cola está llena se descarta el frame más viejo.
"""
import collections
import queue
import threading
import time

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


class ColaSuscriptor(queue.Queue):
    """Cola de frames con el número de frames retirados por saturación."""

    def __init__(self, maxsize):
        super().__init__(maxsize=maxsize)
        self.descartados = 0


class AudioBus:
    def __init__(self, device=None, preferred_rate=None, ring_seconds=10.0, stream_factory=None,
                 max_reintentos=5, espera_inicial_s=0.5, espera_max_s=8.0, silencio_max_s=3.0):
        # Recuperación (A11): si el micrófono se cae o deja de entregar bloques después de haber abierto,
        # se reabre con espera creciente y un tope de intentos seguidos; abierto otra vez, la cuenta
        # vuelve a cero. Agotados los intentos el bus se detiene con `estado == "caido"` y `.error`.
        self.max_reintentos = max_reintentos
        self.espera_inicial_s = espera_inicial_s
        self.espera_max_s = espera_max_s
        self.silencio_max_s = silencio_max_s
        self.estado = "parado"            # parado | ok | recuperando | caido
        self.recuperaciones = 0
        self._bloques_total = 0
        self.device = device
        self.preferred_rate = preferred_rate
        self.error = None
        self.desbordamientos_entrada = 0
        self.bloques_entrada_descartados = 0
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
        if self._hilo is not None and self._hilo.is_alive():
            return self.error is None          # ya corre (o se está recuperando): nunca un segundo hilo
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
            print(f"[AudioBus] Micrófono no disponible: {self.error}", flush=True)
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

    def _espera(self, intento):
        """Segundos antes del intento n (1, 2, …): 0,5 · 1 · 2 · 4 · 8 (tope)."""
        return min(self.espera_max_s, self.espera_inicial_s * 2 ** (intento - 1))

    def _correr(self):
        fabrica = self._stream_factory or _stream_sounddevice(self.device)
        blocksize = round(FRAME_SAMPLES * self._rate / BUS_RATE)
        seguidos = 0
        while not self._parar.is_set():
            antes = self._bloques_total
            try:
                self._sesion(fabrica, blocksize)
                causa = None if self._parar.is_set() else RuntimeError(
                    f"el micrófono dejó de entregar audio ({self.silencio_max_s:g} s)")
            except Exception as exc:
                if not self._listo.is_set():       # nunca abrió: lo informa start() (el agente reintenta)
                    self.error = exc
                    self._listo.set()
                    return
                causa = exc
            if causa is None:
                break
            if self._bloques_total > antes:        # funcionó un rato: la racha de fallos empieza de nuevo
                seguidos = 0
            seguidos += 1
            if seguidos > self.max_reintentos:
                self.error, self.estado = causa, "caido"
                print(f"[AudioBus] Micrófono perdido tras {self.max_reintentos} reintentos: {causa}", flush=True)
                return
            self.estado = "recuperando"
            espera = self._espera(seguidos)
            print(f"[AudioBus] {causa}. Reintento {seguidos}/{self.max_reintentos} en {espera:g} s.", flush=True)
            if self._parar.wait(espera):
                break
            self.recuperaciones += 1
        self.estado = "parado"
        print(
            f"[AudioBus] Cierre: {self.desbordamientos_entrada} avisos de desbordamiento, "
            f"{self.bloques_entrada_descartados} bloques descartados en la entrada, "
            f"{self.descartados} frames descartados en las suscripciones.",
            flush=True)

    def _sesion(self, fabrica, blocksize):
        """Un stream abierto, de la apertura a la parada o a la pérdida del micrófono."""
        with fabrica(samplerate=self._rate, blocksize=blocksize, callback=self._callback) as stream:
            tasa = getattr(stream, "samplerate", None)
            bloque = getattr(stream, "blocksize", None)
            latencia = getattr(stream, "latency", None)
            latencia_ms = f"{latencia * 1000:.2f} ms" if latencia is not None else "desconocida"
            print(
                f"[AudioBus] Frecuencia solicitada {self._rate} Hz, "
                f"efectiva {f'{tasa:g} Hz' if tasa else 'desconocida'}. "
                f"Bloque solicitado {blocksize} muestras, "
                f"bloque del stream {bloque or 'desconocido'} muestras. "
                f"Latencia de entrada {latencia_ms}. "
                f"Bus {BUS_RATE} Hz, {FRAME_SAMPLES} muestras/frame. "
                f"Cola de entrada {self._in_q.maxsize} bloques, anillo {self._ring.maxlen} frames.",
                flush=True)
            while True:                            # lo que quedó de una sesión anterior no es audio de ahora
                try:
                    self._in_q.get_nowait()
                except queue.Empty:
                    break
            self.estado = "ok"
            self._listo.set()
            self._bucle_ensamblado(stream)

    def _callback(self, indata, frames, time_info, status):
        # PortAudio informa eventos de desbordamiento sin indicar cuántas muestras perdió.
        if getattr(status, "input_overflow", False):
            self.desbordamientos_entrada += 1
        try:
            self._in_q.put_nowait(np.array(indata[:, 0], dtype=np.float32, copy=True))
        except queue.Full:
            self.bloques_entrada_descartados += 1

    def _bucle_ensamblado(self, stream=None):
        """Ensambla y publica hasta que se pare el bus o el micrófono deje de entregar (sale sin error:
        `_correr` decide si recuperar)."""
        ensamblador = FrameAssembler()
        ultimo = time.monotonic()
        while not self._parar.is_set():
            try:
                bloque = self._in_q.get(timeout=0.1)
            except queue.Empty:
                if time.monotonic() - ultimo > self.silencio_max_s or getattr(stream, "active", True) is False:
                    return
                continue
            ultimo = time.monotonic()
            self._bloques_total += 1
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
        q = ColaSuscriptor(maxsize=max(maxsize, frames_preroll))
        with self._lock:
            if frames_preroll > 0:
                for frame in list(self._ring)[-frames_preroll:]:
                    q.put_nowait(frame)
            self._subs.append(q)
        return q

    def subscribe_with_history(self, samples):
        """Separa atómicamente el contexto anterior del primer frame en vivo."""
        q = ColaSuscriptor(maxsize=200)
        count = (samples + FRAME_SAMPLES - 1) // FRAME_SAMPLES
        with self._lock:
            history = list(self._ring)[-count:] if count else []
            self._subs.append(q)
        return q, history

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
                    else:
                        q.descartados += 1
                        self.descartados += 1
                    q.put_nowait(frame)
