"""Smart Turn v3 (fin de turno semántico) en ONNX, sin torch ni transformers.

Entrada: log-mel de 80 × 800 (últimos 8 s de audio a 16 kHz, `audio.mel.whisper_log_mel`).
Salida: la sesión devuelve `logits` con forma [1, 1], que en la práctica son probabilidades en
(0, 1): la referencia (pipecat-ai/smart-turn, inference.py) las trata como probabilidades de que
el turno esté completo, y todas las salidas medidas caen en ese rango. Aquí no se aplica sigmoide.
"""
import numpy as np
import onnxruntime as ort

from audio.mel import whisper_log_mel


class SmartTurn:
    def __init__(self, model_path):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self._sesion = ort.InferenceSession(model_path, sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        self._entrada = self._sesion.get_inputs()[0].name

    def prob_completo(self, audio):
        """Probabilidad de que el turno esté completo, usando los últimos 8 s de `audio`."""
        mel = whisper_log_mel(audio)[None].astype(np.float32)
        salida = self._sesion.run(None, {self._entrada: mel})[0]
        return float(np.asarray(salida).reshape(-1)[0])
