"""TTS con Phonon (Gradium, paquete `ptts`), como alternativa a Piper.

Se activa con "tts_motor": "phonon". El modelo (`phonon_modelo`, por defecto el de español de 40m,
que en Hugging Face pide aceptar sus condiciones e iniciar sesión con `hf auth login`) se carga una
sola vez y queda en memoria; la voz es un archivo .safetensors (`phonon_voz`), por ejemplo uno
bajado de Gradium Studio con «Download for Phonon». Todo corre local, sin red, una vez descargado.
"""

import threading

import numpy as np

from core.numeros_habla import numeros_para_voz

VOZ = "bmo"
_LOCK = threading.Lock()
_TTS = None
_CLAVE = None


def _cargar(config):
    """El modelo cargado con la voz registrada (llamar con _LOCK tomado)."""
    global _TTS, _CLAVE
    clave = (config["phonon_modelo"], config["phonon_quant"], config["phonon_voz"])
    if _TTS is None or _CLAVE != clave:
        import ptts
        if config["phonon_hilos"]:
            # Con los 16 hilos de la CPU se pelea con llama-server y va más lento que con 6.
            ptts.set_num_threads(int(config["phonon_hilos"]))
        tts = ptts.TTS(config["phonon_modelo"], quant=config["phonon_quant"], lang="es")
        if config["phonon_voz"]:
            tts.add_voice(VOZ, config["phonon_voz"])
        _TTS, _CLAVE = tts, clave
    return _TTS


def tasa(tts):
    return int(getattr(tts, "sample_rate", 24000))


def sintetizar(config, texto):
    """Texto → (audio_int16, tasa). Lanza la excepción si Phonon no está o falla."""
    with _LOCK:
        tts = _cargar(config)
        audio = tts.synth(numeros_para_voz(texto), voice=VOZ if config["phonon_voz"] else None)
    return a_int16(audio), tasa(tts)


def a_int16(audio):
    audio = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    return (audio * 32767).astype(np.int16)


def stream(config, texto):
    """(iterador de pedazos int16 de ~80 ms, tasa). El primer pedazo ya está generado (así un
    fallo se nota aquí y no a mitad de la reproducción); el resto se genera mientras se lee."""
    with _LOCK:
        tts = _cargar(config)
        fuente = tts.stream(numeros_para_voz(texto), voice=VOZ if config["phonon_voz"] else None)
    try:
        primero = next(fuente)
    except StopIteration:
        return iter(()), tasa(tts)
    return Pedazos(primero, fuente), tasa(tts)


class Pedazos:
    """Iterador de pedazos int16; close() corta la generación aunque no se haya empezado a leer."""

    def __init__(self, primero, fuente):
        self._primero, self._fuente = primero, fuente

    def __iter__(self):
        return self

    def __next__(self):
        if self._primero is not None:
            pedazo, self._primero = self._primero, None
        else:
            pedazo = next(self._fuente)
        return a_int16(pedazo)

    def close(self):
        self._primero = None
        self._fuente.close()


def descargar():
    """Suelta el modelo (al cerrar el agente)."""
    global _TTS, _CLAVE
    with _LOCK:
        _TTS, _CLAVE = None, None
