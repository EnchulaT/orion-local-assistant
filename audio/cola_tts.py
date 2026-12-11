"""Cola del TTS en dos etapas: sintetiza la frase siguiente mientras suena la actual.

Antes un solo hilo sintetizaba y después reproducía cada frase, abriendo un stream de audio por
frase con latencia baja: entre frase y frase quedaba el silencio de la síntesis (~0,5 s) y cualquier
tirón de CPU cortaba el audio (diagnóstico en docs/superpowers/plans/2026-12-06-bugs-tts-y-cara.md).

Ahora:
- el hilo sintetizador saca texto de `ctx.tts_queue` y deja el audio en una cola corta;
- el hilo reproductor lo escribe en UN stream que dura mientras haya frases y se cierra
  drenando (sin perder el final) cuando ya no queda nada pendiente.

`ctx.tts_active` sigue significando «hay algo por decir o sonando»: se enciende al sacar un texto
y se apaga cuando la última frase pendiente terminó de sonar, como antes (`wait_for_tts`).
Las funciones de síntesis y de stream se inyectan, así la cola se prueba sin Piper ni altavoz.
"""
import queue
import threading
import time

import numpy as np

from core.latency import marcar


def aplicar_ganancia(chunk, gain):
    """Escala un chunk int16 por `gain` (ducking). Con ganancia 1.0 devuelve el mismo objeto."""
    if gain == 1.0:
        return chunk
    escalado = np.clip(chunk.astype(np.float32) * gain, -32768, 32767)
    return escalado.astype(np.int16)


def con_silencio_final(audio, rate, ms):
    """`audio` (int16) con `ms` milisegundos de silencio al final.

    Piper termina pegado a la última sílaba; sin este colchón el cierre del stream se comía el
    final, y entre frases seguidas da la pausa natural de un punto.
    """
    n = int(rate * ms / 1000)
    if n <= 0:
        return audio
    return np.concatenate([audio, np.zeros(n, np.int16)])


class ColaTTS:
    """Dos hilos (sintetizar → reproducir) sobre `ctx.tts_queue`.

    sintetizar(texto) -> (texto_limpio, audio_int16, rate) o None si no hay nada que decir.
    abrir_stream(rate) -> objeto con write(bytes), stop() (drena), abort() (corta) y close().
    """

    def __init__(self, ctx, sintetizar, abrir_stream, bloque=1024, cerrar_tras_s=1.0, max_listas=2):
        self.ctx = ctx
        self._sintetizar = sintetizar
        self._abrir_stream = abrir_stream
        self.bloque = bloque
        self.cerrar_tras_s = cerrar_tras_s
        self._listas = queue.Queue(maxsize=max_listas)
        self._pendientes = 0   # textos sacados de tts_queue que todavía no terminaron de sonar
        self._fin = threading.Event()
        self._hilos = []

    # --- ciclo de vida ---
    def iniciar(self):
        for objetivo in (self._bucle_sintesis, self._bucle_reproduccion):
            hilo = threading.Thread(target=objetivo, daemon=True)
            hilo.start()
            self._hilos.append(hilo)

    def detener(self, timeout=2.0):
        self._fin.set()
        for hilo in self._hilos:
            hilo.join(timeout)

    # --- contabilidad de lo pendiente ---
    def _tomar_texto(self):
        with self.ctx.tts_queue_lock:
            if not self.ctx.tts_queue:
                return None
            self._pendientes += 1
            self.ctx.tts_active.set()
            return self.ctx.tts_queue.pop(0)

    def _es_la_ultima(self):
        """¿La frase que suena es lo último pendiente (nada sintetizándose ni en la cola de texto)?"""
        with self.ctx.tts_queue_lock:
            return self._pendientes <= 1 and not self.ctx.tts_queue

    def _terminar_una(self):
        with self.ctx.tts_queue_lock:
            self._pendientes = max(0, self._pendientes - 1)
            if self._pendientes == 0 and not self.ctx.tts_queue:
                self.ctx.tts_active.clear()

    # --- hilo 1: texto → audio ---
    def _bucle_sintesis(self):
        while not self._fin.is_set():
            texto = self._tomar_texto()
            if texto is None:
                time.sleep(0.02)
                continue
            lista = None
            try:
                if not self.ctx.interrupted.is_set():
                    lista = self._sintetizar(texto)
            except Exception as e:
                print(f"[TTS] Falló la síntesis de {texto!r}: {e}", flush=True)
            if lista is None or len(lista[1]) == 0 or self.ctx.interrupted.is_set():
                self._terminar_una()
                continue
            while not self._fin.is_set():
                try:
                    self._listas.put(lista, timeout=0.1)
                    break
                except queue.Full:
                    if self.ctx.interrupted.is_set():
                        self._terminar_una()
                        break

    # --- hilo 2: audio → altavoz ---
    def _bucle_reproduccion(self):
        stream, rate_abierto = None, None
        while not self._fin.is_set():
            try:
                limpio, audio, rate = self._listas.get(timeout=self.cerrar_tras_s)
            except queue.Empty:
                if stream is not None:   # red de seguridad: nada más que decir
                    self._cerrar(stream, drenar=True)
                    stream = None
                continue
            try:
                if self.ctx.interrupted.is_set():
                    continue
                esperar_ack = getattr(self.ctx, "_ack_thread", None)
                if esperar_ack is not None and esperar_ack.is_alive():
                    esperar_ack.join(timeout=2.0)
                if stream is not None and rate != rate_abierto:
                    self._cerrar(stream, drenar=True)
                    stream = None
                if stream is None:
                    stream, rate_abierto = self._abrir_stream(rate), rate
                # Registro de lo que realmente empieza a sonar en este turno (para la memoria).
                if hasattr(self.ctx, "dicho_en_turno"):
                    self.ctx.dicho_en_turno.append(limpio)
                if not self._escribir(stream, audio):
                    self._cerrar(stream, drenar=False)   # interrumpido: cortar ya
                    stream = None
                elif self._es_la_ultima():
                    self._cerrar(stream, drenar=True)    # espera a que suene el final
                    stream = None
            except Exception as e:
                print(f"Audio Error: {e}", flush=True)
                if stream is not None:
                    self._cerrar(stream, drenar=False)
                    stream = None
            finally:
                self.ctx.current_volume = 0
                self._terminar_una()
        if stream is not None:
            self._cerrar(stream, drenar=False)

    def _escribir(self, stream, audio):
        """Escribe por bloques. False si se interrumpió a mitad."""
        for inicio in range(0, len(audio), self.bloque):
            if self.ctx.interrupted.is_set():
                return False
            chunk = aplicar_ganancia(audio[inicio:inicio + self.bloque], getattr(self.ctx, "tts_gain", 1.0))
            self.ctx.current_volume = int(np.max(np.abs(chunk))) if len(chunk) else 0
            marcar(self.ctx, "tts_primer_audio")
            stream.write(chunk.tobytes())
        return True

    @staticmethod
    def _cerrar(stream, drenar):
        try:
            if drenar:
                stream.stop()
            else:
                stream.abort()
        except Exception:
            pass
        try:
            stream.close()
        except Exception:
            pass
