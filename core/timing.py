"""Medición y logging de duración de cada paso del pipeline (grabación,
transcripción, LLM, tool call, TTS...)."""
import contextlib
import time
import datetime


@contextlib.contextmanager
def step_timer(label):
    """Imprime la hora exacta de inicio y, al salir, cuánto tardó ese paso
    del pipeline (grabación, transcripción, LLM, tool call, TTS...). Un solo
    helper reusado en todos los pasos para que el formato sea consistente y
    fácil de grep-ear en los logs (`grep '\\[TIMING\\]'`)."""
    start = time.time()
    print(f"[TIMING] {label}: inicio {datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]}", flush=True)
    try:
        yield
    finally:
        print(f"[TIMING] {label}: {time.time() - start:.2f}s", flush=True)
