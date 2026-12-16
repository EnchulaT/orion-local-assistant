"""Módulo de audio (bus, wake word, grabación, STT, TTS, VAD y fin de turno) de BMO."""
import os

# Sin esto, solo importar sounddevice crea un cliente JACK de PortAudio en PipeWire, siempre activo y que
# fija el «quantum»: el audio de todo el sistema quedaba en bloques de 256 muestras (5 ms) y, con
# llama-server ocupando la CPU, las demás apps (Spotify) se oían entrecortadas (2026-12-12, pw-top con
# decenas de miles de errores). Con PIPEWIRE_NOJACK PortAudio usa solo ALSA (que pasa por PipeWire).
# Va aquí porque `import audio.<lo que sea>` corre esto antes que sounddevice.
os.environ.setdefault("PIPEWIRE_NOJACK", "1")
