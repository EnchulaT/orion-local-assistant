"""Ding-dong de timbre generado con numpy (sin archivos): suena antes de los avisos del timer y los recordatorios.

Dos golpes de campana (Mi5 y luego Do5) con parciales inarmónicos y caída exponencial, para que se
distinga del tono corto que suena tras la palabra de despertar.
"""
import numpy as np

SR = 48000
NOTA_DING = 659.25   # Mi5
NOTA_DONG = 523.25   # Do5
# (múltiplo de la frecuencia, amplitud relativa): fundamental, octava y un parcial de campana.
_PARCIALES = ((1.0, 1.0), (2.0, 0.35), (2.76, 0.15), (4.07, 0.06))


def _golpe(frecuencia, duracion_s, sr):
    t = np.arange(int(duracion_s * sr)) / sr
    onda = sum(amp * np.sin(2 * np.pi * frecuencia * mult * t) * np.exp(-t * (3.0 + 1.5 * mult))
               for mult, amp in _PARCIALES)
    ataque = np.minimum(1.0, t / 0.005)          # 5 ms para que no haga clic al empezar
    cola = np.minimum(1.0, (t[-1] - t) / 0.03)   # 30 ms de salida para que no corte en seco
    return onda * ataque * cola


def generar(sr=SR, volumen=0.45):
    """El ding-dong en int16 mono a `sr` Hz (~1,4 s; pico = `volumen` de la escala completa)."""
    ding = _golpe(NOTA_DING, 0.7, sr)
    dong = _golpe(NOTA_DONG, 1.0, sr)
    inicio_dong = int(0.42 * sr)
    audio = np.zeros(inicio_dong + len(dong))
    audio[:len(ding)] += ding
    audio[inicio_dong:] += dong
    audio *= volumen / np.max(np.abs(audio))
    return np.rint(audio * 32767).astype(np.int16)
