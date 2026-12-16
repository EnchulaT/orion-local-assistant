"""Qué motor de STT transcribe cada turno.

- "stt_engine": "nemotron" (por defecto) transcribe **mientras se graba**: `nuevo_oyente()` da un
  `TranscriptorEnVivo` que la grabación alimenta, y `transcribir()` solo lo cierra.
- "stt_engine": "parakeet" transcribe el WAV al terminar.
- whisper se quitó del proyecto el 2026-12-12: como respaldo casi siempre inventaba texto con ruido
  («¿Cuáles son las que se han hecho?») y gastaba 4–20 s de CPU. Si Nemotron no oyó nada, no hay turno.
"""
import os

from core.correcciones import corregir
from core.timing import step_timer


class SinSTT(RuntimeError):
    """No se pudo cargar ningún motor de STT: el agente no puede oír."""


class Transcriptor:
    def __init__(self, config):
        self.config = config
        self.parakeet = None
        self.nemotron = None
        self._oyente = None   # TranscriptorEnVivo del último turno grabado, pendiente de transcribir()
        self.ultimo_motor = None  # qué motor dio el texto del último turno: "Nemotron" o "Parakeet"

    def cargar(self):
        """Carga el motor de `stt_engine` (nemotron por defecto). Lanza SinSTT si no se puede."""
        motor = self.config.get("stt_engine") or "nemotron"
        if motor not in ("parakeet", "nemotron"):
            motor = "nemotron"
        ruta = self.config.get(f"{motor}_dir") or ""
        if not os.path.isdir(ruta):
            raise SinSTT(f"falta el modelo de {motor} en {ruta} (bash scripts/descargar_modelos.sh)")
        try:
            with step_timer(f"Carga de {motor}"):
                if motor == "parakeet":
                    from audio.stt_parakeet import ParakeetSTT
                    self.parakeet = ParakeetSTT(ruta)
                else:
                    from audio.stt_nemotron import NemotronSTT
                    self.nemotron = NemotronSTT(ruta, idioma=self.config.get("nemotron_idioma") or None,
                                                cola_s=self.config.get("nemotron_cola_s"))
        except Exception as e:
            raise SinSTT(f"no se pudo cargar {motor}: {e}") from e
        print(f"[STT] {motor} activo.", flush=True)

    # --- transcripción en vivo (Nemotron + bus de audio) ---

    def nuevo_oyente(self):
        """Un TranscriptorEnVivo para la grabación que empieza (None sin Nemotron). Descarta el anterior."""
        self.descartar_oyente()
        if self.nemotron is None:
            return None
        from audio.stt_nemotron import TranscriptorEnVivo
        return TranscriptorEnVivo(self.nemotron)

    def guardar_oyente(self, oyente, hubo_audio):
        """Tras grabar: el oyente queda para transcribir() si hubo audio; si no, se descarta."""
        if oyente is None:
            return
        if hubo_audio:
            self._oyente = oyente
        else:
            oyente.descartar()

    def descartar_oyente(self):
        oyente, self._oyente = self._oyente, None
        if oyente is not None:
            oyente.descartar()

    # --- transcribir ---

    def transcribir(self, ruta, prompt_confirmacion=None):
        """Texto del turno grabado en `ruta` (None si no hay nada), con tus correcciones.
        `prompt_confirmacion` se acepta por compatibilidad y no se usa (era el sesgo de whisper)."""
        return corregir(self._transcribir(ruta), self.config.get("stt_correcciones"))

    def _transcribir(self, ruta):
        oyente, self._oyente = self._oyente, None
        texto, motor = None, None
        if oyente is not None:
            motor = "Nemotron"
            with step_timer("Transcripción, Nemotron (en vivo)"):
                texto = oyente.terminar()
        elif self.nemotron is not None:
            motor = "Nemotron"
            texto = self.nemotron.transcribe(ruta)
        elif self.parakeet is not None:
            motor = "Parakeet"
            texto = self.parakeet.transcribe(ruta)
        self.ultimo_motor = motor
        if texto:
            print(f"Heard ({motor}): '{texto}'", flush=True)
            return texto
        print(f"[STT] {motor or 'Sin motor'}: no oí nada.", flush=True)
        return None
