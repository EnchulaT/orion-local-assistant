"""Qué motor de STT transcribe cada turno y cuándo se reintenta con whisper.

- whisper (whisper-server persistente, `WhisperSTT`) siempre está: es el respaldo y el de las
  confirmaciones (con un prompt de sí/no).
- Con "stt_engine": "parakeet" o "nemotron" se carga ese motor. Nemotron además transcribe
  **mientras se graba**: `nuevo_oyente()` da un `TranscriptorEnVivo` que la grabación alimenta, y
  `transcribir()` solo lo cierra.
- Si el motor alterno no oyó nada, se reintenta con whisper solo si el audio tuvo nivel
  (`stt_respaldo_pico_min`), y se descarta lo típico que whisper inventa con ruido.
"""
import os

from audio.stt_whisper import WhisperSTT
from core.correcciones import corregir
from core.alucinaciones import es_alucinacion_de_respaldo
from core.timing import step_timer
from core.turnos import pico, respaldo_permitido, respuesta_confirmacion


def _pico_wav(ruta):
    """Pico del WAV del turno (sin desfase de continua); 1.0 si no se puede leer (no bloquea)."""
    try:
        from audio.stt_nemotron import leer_wav_mono
        return pico(leer_wav_mono(ruta)[0])
    except Exception as e:
        print(f"[STT] No se pudo medir el nivel de {ruta}: {e}", flush=True)
        return 1.0


class Transcriptor:
    def __init__(self, config, whisper=None):
        self.config = config
        self.whisper = whisper if whisper is not None else WhisperSTT(config)
        self.parakeet = None
        self.nemotron = None
        self._oyente = None   # TranscriptorEnVivo del último turno grabado, pendiente de transcribir()
        self.ultimo_motor = None  # qué motor dio el texto del último turno: "Nemotron", "Parakeet" o "whisper"

    def cargar_alterno(self):
        """Carga Parakeet o Nemotron si stt_engine lo pide; si falta el modelo o falla, queda whisper."""
        motor = self.config.get("stt_engine")
        if motor not in ("parakeet", "nemotron"):
            return
        ruta = self.config.get(f"{motor}_dir") or ""
        if not os.path.isdir(ruta):
            print(f"[STT] Falta {ruta}; usando whisper.", flush=True)
            return
        try:
            with step_timer(f"Carga de {motor}"):
                if motor == "parakeet":
                    from audio.stt_parakeet import ParakeetSTT
                    self.parakeet = ParakeetSTT(ruta)
                else:
                    from audio.stt_nemotron import NemotronSTT
                    self.nemotron = NemotronSTT(ruta, idioma=self.config.get("nemotron_idioma") or None)
            print(f"[STT] {motor} activo (whisper queda de respaldo).", flush=True)
        except Exception as e:
            print(f"[STT] No se pudo cargar {motor} ({e}); usando whisper.", flush=True)
            self.parakeet = self.nemotron = None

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
        """Texto del turno grabado en `ruta` (None si no hay nada que valga), con tus correcciones."""
        return corregir(self._transcribir(ruta, prompt_confirmacion), self.config.get("stt_correcciones"))

    def _transcribir(self, ruta, prompt_confirmacion=None):
        oyente, self._oyente = self._oyente, None
        if prompt_confirmacion:
            # Confirmación (sí/no): si Nemotron ya entendió una respuesta clara, no se espera a
            # whisper (tardó 8,4 s en un «no» el 2026-12-03). Si no está claro, whisper con el prompt.
            if oyente is not None:
                with step_timer("Transcripción, Nemotron (en vivo)"):
                    texto = oyente.terminar()
                if texto and respuesta_confirmacion(texto) is not None:
                    print(f"Heard (Nemotron): '{texto}'", flush=True)
                    self.ultimo_motor = "Nemotron"
                    return texto
            self.ultimo_motor = "whisper"
            return self.whisper.transcribe(ruta, prompt_override=prompt_confirmacion)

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
        if texto:
            print(f"Heard ({motor}): '{texto}'", flush=True)
            self.ultimo_motor = motor
            return texto
        if motor is None:
            self.ultimo_motor = "whisper"
            return self.whisper.transcribe(ruta)

        pico_turno = _pico_wav(ruta)
        if not respaldo_permitido(pico_turno, self.config.get("stt_respaldo_pico_min")):
            print(f"[STT] {motor} no devolvió texto y el audio es muy bajo (pico {pico_turno:.3f}); "
                  "sin reintento con whisper.", flush=True)
            return None
        print(f"[STT] {motor} no devolvió texto; reintento con whisper.", flush=True)
        texto = self.whisper.transcribe(ruta)
        self.ultimo_motor = "whisper"
        if texto and es_alucinacion_de_respaldo(texto):
            print(f"[STT] Whisper devolvió «{texto}» donde {motor} no oyó nada: se descarta (ruido).", flush=True)
            return None
        return texto
