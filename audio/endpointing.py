"""Fin de turno por energía sobre frames de 32 ms (mismo criterio que `record_voice_adaptive`).

`EnergyEndpointer` es una máquina de estados pura: no abre audio ni toca la GUI, así que se prueba
con frames sintéticos. El volumen de cada frame es su RMS.
"""
import math
import os

import numpy as np

from core.turnos import frase_incompleta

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


class VadTurnEndpointer:
    """Fin de turno con Silero VAD (voz/silencio) y Smart Turn (¿el turno ya terminó?).

    El silencio corto (`min_silence_ms`) dispara UNA consulta al detector de turno sobre el audio
    desde la primera voz. Si dice que el turno sigue abierto, se espera hasta `max_silence_ms`
    de silencio, que cierra sin consultar. Cada pausa nueva vuelve a consultar una vez.
    """

    def __init__(self, vad, turn, *, min_silence_ms=250, max_silence_ms=1200, turn_threshold=0.5,
                 no_speech_timeout=4.5, min_speech_frames=3, max_silence_incompleta_ms=2500):
        self.vad = vad
        self.turn = turn
        self.min_silencio = max(1, math.ceil(min_silence_ms / FRAME_MS))
        self.max_silencio = max(self.min_silencio, math.ceil(max_silence_ms / FRAME_MS))
        self.max_silencio_incompleta = max(self.max_silencio, math.ceil(max_silence_incompleta_ms / FRAME_MS))
        # Opcional: función que da el texto transcrito hasta ahora (Nemotron en vivo). Si termina a
        # medias (core.turnos.frase_incompleta), ni Smart Turn ni el silencio máximo cortan: se
        # espera hasta max_silencio_incompleta.
        self.texto_parcial = None
        self.umbral_turno = float(turn_threshold)
        self.max_sin_voz = max(1, math.ceil(float(no_speech_timeout) / FRAME_S))
        self.min_voz = max(1, int(min_speech_frames))
        self.primer_voz = None
        self.ultima_voz = None
        self.consultas_turno = 0
        self._frames = []
        self._n = 0
        self._racha = 0
        self._confirmada = False
        self._silencio = 0
        self._consultado = False

    def feed(self, frame):
        idx = self._n
        self._n += 1
        self._frames.append(np.asarray(frame, np.float32))
        voz = bool(self.vad.is_speech(frame))

        if not self._confirmada:
            if voz:
                self._racha += 1
                if self._racha >= self.min_voz:
                    self._confirmada = True
                    self.primer_voz = idx - self.min_voz + 1
                    self.ultima_voz = idx
                    self._silencio = 0
                    return HABLANDO
                return ESPERANDO
            self._racha = 0
            if self._n >= self.max_sin_voz:
                return SIN_VOZ
            return ESPERANDO

        if voz:
            self.ultima_voz = idx
            self._silencio = 0
            self._consultado = False
            return HABLANDO

        self._silencio += 1
        if self._silencio >= self.max_silencio_incompleta:
            return FIN
        if self._silencio == self.max_silencio:
            return HABLANDO if self._a_medias() else FIN
        if self._silencio > self.max_silencio:
            return HABLANDO          # ya se vio que la frase quedó a medias
        if self._silencio >= self.min_silencio and not self._consultado:
            self._consultado = True
            self.consultas_turno += 1
            audio = np.concatenate(self._frames[self.primer_voz:])
            if self.turn.prob_completo(audio) >= self.umbral_turno and not self._a_medias():
                return FIN
        return HABLANDO

    def _a_medias(self):
        if self.texto_parcial is None:
            return False
        try:
            texto = self.texto_parcial()
        except Exception:
            return False
        if frase_incompleta(texto):
            print(f"[TURNO] La frase va a medias («…{texto[-40:]}»): sigo escuchando.", flush=True)
            return True
        return False


_TURNO_CACHE = {}


def _turno_cacheado(ruta):
    """El modelo de turno pesa poco y no tiene estado: se carga una vez por proceso."""
    if ruta not in _TURNO_CACHE:
        from audio.turn import SmartTurn
        _TURNO_CACHE[ruta] = SmartTurn(ruta)
    return _TURNO_CACHE[ruta]


def cargar_endpointer_vad(config, no_speech_timeout):
    """Crea un VadTurnEndpointer, o None (con aviso) si falta algún modelo: el llamador usa energía."""
    ruta_vad = config.get("vad_model", "models/silero_vad.onnx")
    ruta_turno = config.get("turn_model", "models/smart-turn-v3.onnx")
    for ruta in (ruta_vad, ruta_turno):
        if not os.path.exists(ruta):
            print(f"[VAD] Falta {ruta}; usando endpointing por energía", flush=True)
            return None
    from audio.vad import SileroVAD
    return VadTurnEndpointer(
        SileroVAD(ruta_vad, threshold=config.get("vad_threshold", 0.5)),  # con estado: uno por turno
        _turno_cacheado(ruta_turno),
        min_silence_ms=config.get("vad_min_silence_ms", 250),
        max_silence_ms=config.get("turn_max_silence_ms", 1200),
        turn_threshold=config.get("turn_threshold", 0.5),
        no_speech_timeout=no_speech_timeout,
        max_silence_incompleta_ms=config.get("turn_max_silence_incompleta_ms", 2500),
    )
