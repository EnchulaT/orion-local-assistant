"""Avisos que piden recibo: el texto viaja por la cola de voz con su `al_sonar` (D12)."""


class Aviso(str):
    """Un texto para decir. `al_sonar(True)` cuando sonó (o la usuaria lo cortó), `al_sonar(False)`
    si no se pudo decir."""

    def __new__(cls, texto, al_sonar):
        aviso = super().__new__(cls, texto)
        aviso.al_sonar = al_sonar
        return aviso


def recibo(al_sonar, ok):
    """Llama al recibo sin que un fallo suyo tumbe el hilo de audio."""
    if al_sonar is None:
        return
    try:
        al_sonar(ok)
    except Exception as e:
        print(f"[AVISOS] No pude anotar la entrega: {e}", flush=True)
