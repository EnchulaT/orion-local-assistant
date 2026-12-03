"""Fin de turno por energía sobre frames de 32 ms (mismo criterio que `record_voice_adaptive`).

`EnergyEndpointer` es una máquina de estados pura: no abre audio ni toca la GUI, así que se prueba
con frames sintéticos. El volumen de cada frame es su RMS.
"""
import numpy as np

ESPERANDO = "esperando"   # aún calibrando o sin voz confirmada
HABLANDO = "hablando"     # voz confirmada, esperando el silencio final
FIN = "fin"               # silencio suficiente tras la voz: cerrar el turno
SIN_VOZ = "sin_voz"       # no hubo voz dentro de `no_speech_timeout`

FRAME_MS = 32
FRAME_S = FRAME_MS / 1000.0
FRAMES_PARA_VOZ = 2       # frames seguidos por encima del umbral para declarar voz


def _rms(frame):
    arr = np.asarray(frame, np.float32)
    return float(np.sqrt(np.mean(arr * arr))) if arr.size else 0.0


class EnergyEndpointer:
    def __init__(self, config, no_speech_timeout):
        self.umbral_base = float(config.get("silence_threshold", 0.0006))
        self.calibracion_frames = max(1, round(float(config.get("noise_calibration_seconds", 0.25)) / FRAME_S))
        self.silencio_frames = max(1, round(float(config.get("silence_duration", 0.7)) / FRAME_S))
        self.max_sin_voz_frames = max(1, round(float(no_speech_timeout) / FRAME_S))

        self._n = 0
        self._niveles_calibracion = []
        self._umbral_efectivo = self.umbral_base
        self._umbral_voz = self.umbral_base * 1.4
        self._voz_seguidos = 0
        self._voz_detectada = False
        self._silencio = 0
        self.primer_voz = None
        self.ultima_voz = None

    def feed(self, frame):
        idx = self._n
        self._n += 1
        nivel = _rms(frame)

        if self._n <= self.calibracion_frames:
            self._niveles_calibracion.append(nivel)
            return ESPERANDO
        if self._n == self.calibracion_frames + 1:
            piso = float(np.mean(self._niveles_calibracion)) if self._niveles_calibracion else 0.0
            self._umbral_efectivo = max(self.umbral_base, piso * 2.0)
            self._umbral_voz = max(self.umbral_base * 1.4, piso * 2.4)

        if not self._voz_detectada:
            if nivel >= self._umbral_voz:
                if self.primer_voz is None:
                    self.primer_voz = idx
                self.ultima_voz = idx
                self._voz_seguidos += 1
                if self._voz_seguidos >= FRAMES_PARA_VOZ:
                    self._voz_detectada = True
                    self._silencio = 0
                    return HABLANDO
                return ESPERANDO
            self._voz_seguidos = 0
            self.primer_voz = None
            if (self._n - self.calibracion_frames) >= self.max_sin_voz_frames:
                return SIN_VOZ
            return ESPERANDO

        if nivel >= self._umbral_efectivo:
            self.ultima_voz = idx
            self._silencio = 0
            return HABLANDO
        self._silencio += 1
        if self._silencio >= self.silencio_frames:
            return FIN
        return HABLANDO
