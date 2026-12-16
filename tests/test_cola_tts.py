import threading
import time

import numpy as np

from audio.cola_tts import ColaTTS, con_silencio_final

RATE = 1000


class Ctx:
    def __init__(self):
        self.tts_queue, self.tts_queue_lock = [], threading.Lock()
        self.tts_active, self.interrupted = threading.Event(), threading.Event()
        self.tts_gain, self.current_volume = 1.0, 0
        self.dicho_en_turno = []


class Stream:
    def __init__(self, registro, rate, lento_s=0.0):
        self.registro, self.rate, self.lento_s = registro, rate, lento_s
        self.escrito = []
        self.cierre = None
        registro.append(self)

    def write(self, datos):
        time.sleep(self.lento_s)
        self.escrito.append(datos)

    def stop(self):
        self.cierre = "drenado"

    def abort(self):
        self.cierre = "cortado"

    def close(self):
        pass

    def muestras(self):
        return np.frombuffer(b"".join(self.escrito), np.int16)


def sintetizador(registro_sintesis, dur_s=0.0, valor=100):
    def sintetizar(texto):
        registro_sintesis.append((texto, time.monotonic()))
        time.sleep(dur_s)
        return texto, np.full(200, valor, np.int16), RATE
    return sintetizar


def esperar(cond, timeout=3.0):
    limite = time.monotonic() + timeout
    while not cond() and time.monotonic() < limite:
        time.sleep(0.01)
    return cond()


def cola_con(ctx, streams, sintesis, lento_s=0.0, dur_s=0.0):
    cola = ColaTTS(ctx, sintetizador(sintesis, dur_s), lambda rate: Stream(streams, rate, lento_s),
                   bloque=50, cerrar_tras_s=0.3)
    cola.iniciar()
    return cola


def test_silencio_final_agrega_ceros():
    audio = con_silencio_final(np.ones(10, np.int16), 1000, 5)
    assert audio.tolist() == [1] * 10 + [0] * 5


def test_varias_frases_un_solo_stream_y_se_drena_al_final():
    ctx, streams, sintesis = Ctx(), [], []
    ctx.tts_queue.extend(["uno", "dos", "tres"])
    cola = cola_con(ctx, streams, sintesis)
    try:
        assert esperar(lambda: not ctx.tts_active.is_set() and ctx.dicho_en_turno == ["uno", "dos", "tres"])
        assert esperar(lambda: streams and streams[-1].cierre == "drenado")
        assert len(streams) == 1 and len(streams[0].muestras()) == 600
    finally:
        cola.detener()


def test_sintetiza_la_siguiente_mientras_suena_la_actual():
    ctx, streams, sintesis = Ctx(), [], []
    ctx.tts_queue.extend(["uno", "dos"])
    # cada bloque tarda 0,05 s en «sonar»: 4 bloques = 0,2 s por frase
    cola = cola_con(ctx, streams, sintesis, lento_s=0.05)
    try:
        assert esperar(lambda: len(sintesis) == 2)
        # «dos» se sintetizó antes de que «uno» terminara de sonar
        assert sintesis[1][1] - sintesis[0][1] < 0.15
        assert esperar(lambda: not ctx.tts_active.is_set())
    finally:
        cola.detener()


def test_tts_active_sigue_encendido_hasta_que_suena_lo_ultimo():
    ctx, streams, sintesis = Ctx(), [], []
    ctx.tts_queue.append("uno")
    cola = cola_con(ctx, streams, sintesis, lento_s=0.05)
    try:
        assert esperar(ctx.tts_active.is_set)
        assert esperar(lambda: streams and len(streams[0].escrito) >= 1)
        assert ctx.tts_active.is_set()          # todavía suena
        assert esperar(lambda: not ctx.tts_active.is_set())
        assert streams[0].cierre == "drenado"   # se apagó después de drenar, no antes
    finally:
        cola.detener()


def test_interrupcion_corta_el_stream_y_descarta_lo_pendiente():
    ctx, streams, sintesis = Ctx(), [], []
    ctx.tts_queue.extend(["uno", "dos", "tres"])
    cola = cola_con(ctx, streams, sintesis, lento_s=0.05)
    try:
        assert esperar(lambda: streams and len(streams[0].escrito) >= 1)
        ctx.interrupted.set()
        with ctx.tts_queue_lock:
            ctx.tts_queue.clear()
        assert esperar(lambda: not ctx.tts_active.is_set())
        assert streams[0].cierre == "cortado"
        assert "tres" not in ctx.dicho_en_turno
    finally:
        cola.detener()


def test_ganancia_se_aplica_al_escribir():
    ctx, streams, sintesis = Ctx(), [], []
    ctx.tts_gain = 0.5
    ctx.tts_queue.append("uno")
    cola = cola_con(ctx, streams, sintesis)
    try:
        assert esperar(lambda: not ctx.tts_active.is_set())
        assert set(streams[0].muestras().tolist()) == {50}
    finally:
        cola.detener()


def test_sintesis_vacia_o_fallida_no_deja_tts_active_pegado():
    ctx, streams = Ctx(), []

    def sintetizar(texto):
        if texto == "falla":
            raise RuntimeError("piper murió")
        return None

    cola = ColaTTS(ctx, sintetizar, lambda rate: Stream(streams, rate), cerrar_tras_s=0.3)
    ctx.tts_queue.extend(["falla", "vacía"])
    cola.iniciar()
    try:
        assert esperar(lambda: not ctx.tts_queue and not ctx.tts_active.is_set())
        assert streams == []
    finally:
        cola.detener()


class Pedazos:
    """Iterador de pedazos como el de Phonon: registra si se cerró."""

    def __init__(self, n, valor=7, pausa_s=0.0):
        self.restantes, self.valor, self.pausa_s, self.cerrado = n, valor, pausa_s, False

    def __iter__(self):
        return self

    def __next__(self):
        if self.cerrado or self.restantes == 0:
            raise StopIteration
        self.restantes -= 1
        time.sleep(self.pausa_s)
        return np.full(80, self.valor, np.int16)

    def close(self):
        self.cerrado = True


def test_pedazos_en_streaming_suenan_todos_y_se_cierran():
    ctx, streams = Ctx(), []
    fuentes = []

    def sintetizar(texto):
        fuentes.append(Pedazos(5))
        return texto, fuentes[-1], RATE
    cola = ColaTTS(ctx, sintetizar, lambda rate: Stream(streams, rate), bloque=50, cerrar_tras_s=0.3)
    ctx.tts_queue.extend(["uno", "dos"])
    cola.iniciar()
    try:
        assert esperar(lambda: not ctx.tts_active.is_set() and ctx.dicho_en_turno == ["uno", "dos"])
        assert esperar(lambda: streams and streams[-1].cierre == "drenado")
        assert len(streams) == 1 and len(streams[0].muestras()) == 2 * 5 * 80
        assert all(f.cerrado for f in fuentes)
    finally:
        cola.detener()


def test_interrumpir_a_mitad_corta_la_generacion():
    ctx, streams = Ctx(), []
    fuente = Pedazos(1000, pausa_s=0.005)
    cola = ColaTTS(ctx, lambda texto: (texto, fuente, RATE), lambda rate: Stream(streams, rate),
                   bloque=50, cerrar_tras_s=0.3)
    ctx.tts_queue.append("largo")
    cola.iniciar()
    try:
        assert esperar(lambda: streams and streams[0].escrito)
        ctx.interrupted.set()
        assert esperar(lambda: fuente.cerrado and not ctx.tts_active.is_set())
        assert streams[0].cierre == "cortado" and fuente.restantes > 0
    finally:
        cola.detener()
