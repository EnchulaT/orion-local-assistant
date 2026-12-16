"""A11: recuperación controlada del micrófono (desconexión, retorno, fallo persistente, parada)."""
import threading
import time
from contextlib import contextmanager

import numpy as np

from audio.bus import AudioBus
from tests.test_cola_tts import esperar


class Dispositivo:
    """`guion` decide qué pasa en cada apertura: 'ok' entrega audio hasta `corte` bloques y calla;
    'falla' no abre; 'cae' abre, entrega unos bloques y lanza una excepción."""

    def __init__(self, *guion, bloques=20):
        self.guion, self.bloques, self.aperturas = list(guion), bloques, 0
        self.hilos = []

    def __call__(self, **kw):
        self.aperturas += 1
        paso = self.guion[min(self.aperturas - 1, len(self.guion) - 1)]
        if paso == "falla":
            raise RuntimeError("dispositivo ausente")
        callback = kw["callback"]

        @contextmanager
        def stream():
            fin = threading.Event()

            def alimentar():
                for _ in range(self.bloques if paso != "estable" else 10 ** 9):
                    if fin.is_set():
                        return
                    callback(np.full((kw["blocksize"], 1), 0.01, np.float32), kw["blocksize"], None, None)
                    time.sleep(0.004)
            t = threading.Thread(target=alimentar, daemon=True)
            self.hilos.append(t)
            t.start()
            try:
                yield object()
                if paso == "cae":
                    raise OSError("se desconectó")
            finally:
                fin.set()
        return stream()


def bus_con(dispositivo, **kw):
    kw = {"max_reintentos": 3, "espera_inicial_s": 0.01, "espera_max_s": 0.04, "silencio_max_s": 0.15, **kw}
    bus = AudioBus(stream_factory=dispositivo, **kw)
    assert bus.start()
    return bus


def hilos_del_bus():
    return [t for t in threading.enumerate() if t.name == "AudioBus"]


def test_espera_creciente_con_tope():
    bus = AudioBus(stream_factory=lambda **k: None, espera_inicial_s=0.5, espera_max_s=8)
    assert [bus._espera(n) for n in range(1, 7)] == [0.5, 1, 2, 4, 8, 8]


def test_desconexion_y_retorno_vuelven_a_entregar_audio():
    d = Dispositivo("ok", "falla", "estable")          # entrega y calla; falla una vez; vuelve
    bus = bus_con(d)
    q = bus.subscribe(maxsize=2000)
    try:
        assert esperar(lambda: bus.recuperaciones >= 1 and bus.estado == "ok" and d.aperturas == 3, 5)
        assert esperar(lambda: not q.empty())
        assert bus.error is None and len(hilos_del_bus()) == 1
    finally:
        bus.stop()
    assert hilos_del_bus() == []


def test_excepcion_del_stream_tambien_se_recupera():
    d = Dispositivo("cae", "estable")
    bus = bus_con(d)
    try:
        assert esperar(lambda: d.aperturas == 2 and bus.estado == "ok", 5)
    finally:
        bus.stop()


def test_fallo_persistente_se_rinde_tras_los_reintentos_sin_ciclo_infinito():
    d = Dispositivo("ok", "falla")                      # tras caer, nunca más abre
    bus = bus_con(d, max_reintentos=3)
    try:
        assert esperar(lambda: bus.estado == "caido", 5)
        assert d.aperturas == 1 + 3 and bus.error is not None
        time.sleep(0.2)
        assert d.aperturas == 4 and hilos_del_bus() == []     # no sigue intentando
    finally:
        bus.stop()


def test_la_racha_de_fallos_se_reinicia_si_funcionó_un_rato():
    d = Dispositivo("ok", "falla", "ok", "falla", "ok", "falla", "estable")
    bus = bus_con(d, max_reintentos=2)
    try:
        assert esperar(lambda: d.aperturas >= 7 and bus.estado == "ok", 8)   # 3 caídas > 2 reintentos, pero con audio entre ellas
    finally:
        bus.stop()


def test_parar_durante_la_espera_corta_la_recuperacion_sin_hilos_extra():
    d = Dispositivo("ok", "falla")
    bus = bus_con(d, max_reintentos=5, espera_inicial_s=30, espera_max_s=30)
    assert esperar(lambda: bus.estado == "recuperando", 5)
    aperturas = d.aperturas
    t0 = time.monotonic()
    bus.stop()
    assert time.monotonic() - t0 < 1.5
    assert hilos_del_bus() == [] and d.aperturas == aperturas and bus.estado == "parado"


def test_start_repetido_no_duplica_el_hilo():
    d = Dispositivo("estable")
    bus = bus_con(d)
    try:
        assert bus.start() is True
        assert len(hilos_del_bus()) == 1 and d.aperturas == 1
    finally:
        bus.stop()


def test_si_nunca_abre_start_informa_y_no_reintenta_por_su_cuenta():
    d = Dispositivo("falla")
    bus = AudioBus(stream_factory=d, espera_inicial_s=0.01)
    assert bus.start() is False and "ausente" in str(bus.error)
    time.sleep(0.1)
    assert d.aperturas == 1
