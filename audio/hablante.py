"""Filtro del modo charla: ¿esto me lo dijeron a mí, o es la tele / otra gente?

Sin wake word no hay una señal limpia, así que se combinan tres pistas, cada una barata:
  - nivel: hablas cerca del micrófono (percentil 90 del RMS por frame, `charla_nivel_min`);
  - voz: parecido con tu perfil de voz (WeSpeaker vía sherpa-onnx, ~80 ms por turno;
    `charla_voz_min`). El perfil (models/hablante/perfil.npy) se arma con
    scripts/perfil_voz.py a partir de tus grabaciones; sin perfil, esta pista no se usa;
  - texto: al menos `charla_palabras_min` palabras que no sean basura.

Medido el 2026-12-04 (corpus propio vs 13 min de ambiente de la casa): voz ≥ 0,65 y nivel ≥ 0,04
te aceptan el 95 % y dejan pasar ~26 % de los trozos de ambiente con sonido (el ambiente grabado
quizá también tenga tu voz). Por eso cada decisión queda en el log ([CHARLA]) para calibrar.
"""
import os
import wave

import numpy as np

from core.alucinaciones import es_basura, normalizar


def leer_wav(ruta):
    with wave.open(str(ruta), "rb") as w:
        sr = w.getframerate()
        datos = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels())[:, 0]
    return datos.astype(np.float32) / 32768.0, sr


def nivel(muestras, frame=512):
    """Percentil 90 del RMS por frame: cuán fuerte se oyó la voz (no el silencio alrededor)."""
    n = len(muestras) // frame * frame
    if n == 0:
        return 0.0
    rms = np.sqrt(np.mean(muestras[:n].reshape(-1, frame) ** 2, axis=1))
    return float(np.percentile(rms, 90))


class VerificadorVoz:
    def __init__(self, modelo, perfil=None, hilos=2):
        import sherpa_onnx
        self._ex = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(modelo), num_threads=hilos))
        self.perfil = None
        if perfil and os.path.exists(perfil):
            self.perfil = np.load(perfil)

    def embedding(self, muestras, sr):
        s = self._ex.create_stream()
        s.accept_waveform(sr, muestras)
        s.input_finished()
        if not self._ex.is_ready(s):
            return None
        e = np.asarray(self._ex.compute(s), np.float32)
        return e / (np.linalg.norm(e) or 1.0)

    def parecido(self, muestras, sr):
        """Coseno con tu perfil (−1…1), o None sin perfil o con audio muy corto."""
        if self.perfil is None:
            return None
        e = self.embedding(muestras, sr)
        return None if e is None else float(e @ self.perfil)


class FiltroCharla:
    def __init__(self, config, verificador=None):
        self.nivel_min = float(config.get("charla_nivel_min", 0.04))
        self.voz_min = float(config.get("charla_voz_min", 0.65))
        self.palabras_min = int(config.get("charla_palabras_min", 2))
        self.verificador = verificador

    def aceptar(self, ruta_wav, texto):
        """(acepta, motivo) para un turno oído en modo charla."""
        if not texto or es_basura(texto) or len(normalizar(texto).split()) < self.palabras_min:
            return False, f"texto corto o basura ({texto!r})"
        muestras, sr = leer_wav(ruta_wav)
        n = nivel(muestras)
        if n < self.nivel_min:
            return False, f"lejos del micrófono (nivel {n:.3f} < {self.nivel_min})"
        voz = self.verificador.parecido(muestras, sr) if self.verificador else None
        if voz is not None and voz < self.voz_min:
            return False, f"no parece tu voz ({voz:.2f} < {self.voz_min}, nivel {n:.3f})"
        return True, f"nivel {n:.3f}" + (f", voz {voz:.2f}" if voz is not None else ", sin perfil de voz")


def cargar_filtro(config):
    """FiltroCharla con verificador de voz si están el modelo y sherpa-onnx; si no, sin él."""
    modelo = config.get("charla_modelo_voz", "models/hablante/wespeaker_en_voxceleb_resnet34.onnx")
    verificador = None
    if os.path.exists(modelo):
        try:
            verificador = VerificadorVoz(modelo, config.get("charla_perfil_voz", "models/hablante/perfil.npy"))
            if verificador.perfil is None:
                print("[CHARLA] Sin perfil de voz (scripts/perfil_voz.py): filtro solo por nivel y texto.",
                      flush=True)
        except Exception as e:
            print(f"[CHARLA] No pude cargar el verificador de voz: {e}", flush=True)
    return FiltroCharla(config, verificador)


class PuertaVoz:
    """Puerta tras el wake word: ¿este turno es tu voz? Falla abierta: ante la duda acepta
    (nunca dejar a BMO sordo por un fallo del verificador). `umbral=None` la apaga."""

    def __init__(self, umbral, verificador):
        self.umbral = umbral
        self.verificador = verificador

    def aceptar(self, muestras, sr):
        """(acepta, motivo)."""
        if self.umbral is None:
            return True, "puerta apagada"
        if self.verificador is None:
            return True, "sin verificador de voz"
        try:
            voz = self.verificador.parecido(muestras, sr)
        except Exception as e:
            return True, f"verificador falló ({e})"
        if voz is None:
            return True, "audio corto o sin perfil de voz"
        if voz < self.umbral:
            return False, f"no parece tu voz ({voz:.2f} < {self.umbral:.2f})"
        return True, f"voz {voz:.2f} ≥ {self.umbral:.2f}"

    def aceptar_wav(self, ruta):
        """Como `aceptar`, leyendo el WAV del turno. Si no se puede leer, acepta (falla abierta)."""
        if self.umbral is None:
            return True, "puerta apagada"
        try:
            muestras, sr = leer_wav(ruta)
        except Exception as e:
            return True, f"no se pudo leer el audio ({e})"
        return self.aceptar(muestras, sr)


def cargar_puerta(config):
    """PuertaVoz con el umbral `voz_puerta_min`; sin umbral no carga el modelo."""
    umbral = config.get("voz_puerta_min")
    if umbral is None:
        return PuertaVoz(None, None)
    modelo = config.get("charla_modelo_voz", "models/hablante/wespeaker_en_voxceleb_resnet34.onnx")
    verificador = None
    if os.path.exists(modelo):
        try:
            verificador = VerificadorVoz(modelo, config.get("charla_perfil_voz", "models/hablante/perfil.npy"))
        except Exception as e:
            print(f"[VOZ] No pude cargar el verificador de voz: {e}", flush=True)
    return PuertaVoz(float(umbral), verificador)
