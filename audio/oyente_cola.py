"""Modo charla: seguir escuchando mientras el asistente piensa, busca o habla, y guardar en una cola lo
que digas («busca noticias de Cali» … «y préndeme el televisor»). Al terminar el turno, el agente
ejecuta la cola en orden.

Lo que se parezca a lo que el asistente está diciendo se descarta: sin cancelación de eco, el
micrófono lo oye por el parlante (core/turnos.es_eco). Las piezas (grabar, transcribir, aceptar, qué
se dijo) llegan como funciones, así se prueba sin micrófono.
"""
import threading

from core.alucinaciones import es_basura
from core.turnos import es_eco, sin_conector_inicial


class OyenteCola:
    def __init__(self, grabar, transcribir, aceptar, dicho, al_encolar=None):
        """grabar(parar) → ruta del WAV o None; transcribir(ruta) → texto; aceptar(ruta, texto) →
        (bool, motivo); dicho() → frases que el asistente dijo o va a decir; al_encolar(texto) opcional
        (p. ej. un tono de «te oí»)."""
        self._grabar, self._transcribir, self._aceptar, self._dicho = grabar, transcribir, aceptar, dicho
        self._al_encolar = al_encolar
        self._parar = threading.Event()
        self._hilo = None
        self.textos = []

    def iniciar(self):
        self._hilo = threading.Thread(target=self._bucle, daemon=True, name="oyente-cola")
        self._hilo.start()
        return self

    def parar(self, espera_s=20.0):
        """Deja de escuchar (si estás hablando, espera a que termines la frase) y devuelve la cola."""
        self._parar.set()
        if self._hilo is not None:
            self._hilo.join(espera_s)
        return list(self.textos)

    def _bucle(self):
        while not self._parar.is_set():
            try:
                self.oir_una_vez()
            except Exception as e:          # un fallo aquí no puede tumbar el turno
                print(f"[COLA] Error escuchando: {e}", flush=True)
                self._parar.wait(0.5)

    def oir_una_vez(self):
        ruta = self._grabar(self._parar)
        if not ruta:
            return None
        texto = (self._transcribir(ruta) or "").strip()
        if not texto or es_basura(texto):
            return None
        if es_eco(texto, self._dicho()):
            print(f"[COLA] Descarto «{texto[:60]}»: es mi propia voz (eco)", flush=True)
            return None
        ok, motivo = self._aceptar(ruta, texto)
        if not ok:
            print(f"[COLA] Ignoro «{texto[:60]}»: {motivo}", flush=True)
            return None
        texto = sin_conector_inicial(texto)
        print(f"[COLA] Anoto para después: «{texto[:60]}» ({motivo})", flush=True)
        self.textos.append(texto)
        if self._al_encolar:
            self._al_encolar(texto)
        return texto
