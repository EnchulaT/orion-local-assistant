"""Silero VAD (v5) en ONNX, sin torch.

Procesa frames de 512 muestras a 16 kHz (32 ms). El modelo necesita 64 muestras de contexto del
frame anterior, y mantiene un estado recurrente que hay que reiniciar entre turnos.
"""
import numpy as np
import onnxruntime as ort

FRAME_SAMPLES = 512
CONTEXTO = 64
SAMPLE_RATE = 16000


class SileroVAD:
    def __init__(self, model_path, threshold=0.5):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self._sesion = ort.InferenceSession(model_path, sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        self.threshold = float(threshold)
        self.reset()

    def reset(self):
        self._estado = np.zeros((2, 1, 128), np.float32)
        self._contexto = np.zeros(CONTEXTO, np.float32)

    def prob(self, frame):
        x = np.asarray(frame, np.float32).reshape(-1)
        if x.size != FRAME_SAMPLES:
            raise ValueError(f"Se esperaban {FRAME_SAMPLES} muestras, llegaron {x.size}")
        entrada = np.concatenate([self._contexto, x]).reshape(1, -1)
        salida, estado_nuevo = self._sesion.run(
            ["output", "stateN"],
            {"input": entrada, "state": self._estado, "sr": np.array(SAMPLE_RATE, np.int64)},
        )
        self._estado = estado_nuevo
        self._contexto = x[-CONTEXTO:].copy()
        return float(salida.reshape(-1)[0])

    def is_speech(self, frame):
        return self.prob(frame) >= self.threshold
