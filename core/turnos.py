"""Reglas puras de turnos: qué dispara la escucha, qué se guarda en memoria y el barge-in.

Sin audio, sin GUI y sin hilos: todo se prueba con valores directos.
"""
import random
import re
import time

import numpy as np


def pico(muestras):
    """Pico absoluto (float en [0, 1]) quitando el desfase de continua del micrófono USB."""
    m = np.asarray(muestras, np.float32).reshape(-1)
    if m.size == 0:
        return 0.0
    return float(np.max(np.abs(m - m.mean())))


def elegir_disparador(confirmacion_pendiente, hubo_barge_in, follow_up_s, hubo_respuesta,
                      pregunta_pendiente=False, charla=False):
    """Decide por qué empieza la siguiente escucha. Devuelve "CONFIRM", "PREGUNTA", "BARGE",
    "CHARLA", "FOLLOW" o None.

    Prioridad: confirmación pendiente (apagar/reiniciar) > pregunta de BMO > barge-in > modo charla >
    conversación continua. None significa que hay que esperar el wake word.
    """
    if confirmacion_pendiente:
        return "CONFIRM"
    if pregunta_pendiente:
        return "PREGUNTA"
    if hubo_barge_in:
        return "BARGE"
    if charla:
        return "CHARLA"
    if follow_up_s > 0 and hubo_respuesta:
        return "FOLLOW"
    return None


def elegir_frase_puente(frases, ultima, rng=random):
    """Frase de espera al azar; nunca repite la última dicha si hay más de una."""
    candidatas = [f for f in frases if f != ultima] if len(frases) > 1 else list(frases)
    return rng.choice(candidatas)


def preroll_para(disparador, motivo_barge, confirm_ms):
    """Segundos de audio previo que se incluyen al empezar a grabar.

    Solo un barge-in por VOZ lo necesita: el usuario ya empezó a hablar antes de que se
    confirmara el corte. Tras el wake word (o un barge-in por wake word) el audio previo es
    «bmo» mismo: el endpointer lo tomaba como la frase completa y cortaba en ~0,5 s.
    """
    if disparador == "BARGE" and motivo_barge == "voz":
        return confirm_ms / 1000.0 + 0.5
    return 0.0


def texto_para_memoria(texto_completo, dicho, interrumpido):
    """Texto de la respuesta que se guarda en memoria.

    Si BMO fue interrumpido, solo lo que llegó a decir, SIN marca: con «[interrumpido]» en el
    historial, el modelo de 3B lo copiaba como respuesta y BMO decía «interrumpido». Devuelve ""
    si no alcanzó a decir nada (ese turno no se guarda como respuesta).
    """
    if not interrumpido:
        return texto_completo
    return " ".join(dicho)


class BargeInDecider:
    """Decide cuándo bajar el volumen de BMO, confirmar que el usuario habla o restaurarlo.

    - `duck_frames` frames de voz seguidos → "bajar" (una vez).
    - `confirm_frames` frames de voz seguidos → "confirmar" (una vez; luego se reinicia todo).
    - Si tras "bajar" pasan `restore_frames` frames sin confirmar → "restaurar" (y se reinicia).
    - Un frame sin voz corta la racha, pero no el reloj de restauración.
    """

    def __init__(self, duck_frames, confirm_frames, restore_frames):
        self.duck_frames = int(duck_frames)
        self.confirm_frames = int(confirm_frames)
        self.restore_frames = int(restore_frames)
        self.reset()

    def reset(self):
        self._racha = 0
        self._reloj = 0
        self._bajado = False

    def feed(self, hay_voz):
        self._racha = self._racha + 1 if hay_voz else 0
        if self._bajado:
            self._reloj += 1

        if self._racha >= self.confirm_frames:
            self.reset()
            return "confirmar"
        if not self._bajado and self._racha >= self.duck_frames:
            self._bajado = True
            self._reloj = 0
            return "bajar"
        if self._bajado and self._reloj >= self.restore_frames:
            self.reset()
            return "restaurar"
        return "nada"


class BuzonAvisos:
    """Avisos que no vienen de un turno (p. ej. «¡Se acabó el timer!», desde otro hilo).

    Fuera de un turno se dicen de inmediato con `decir(msg)`. Dentro de un turno (grabando,
    pensando o respondiendo) esperan a `terminar_turno()`: antes el timer hablaba encima de la
    grabación y su audio contaba como primer audio del turno ([LAT] negativo).
    """

    def __init__(self, decir):
        import threading
        self._decir = decir
        self._candado = threading.Lock()
        self._en_turno = False
        self._pendientes = []

    def avisar(self, msg):
        with self._candado:
            if self._en_turno:
                self._pendientes.append(msg)
                return
        self._decir(msg)

    def empezar_turno(self):
        with self._candado:
            self._en_turno = True

    def terminar_turno(self):
        """Cierra el turno y dice los avisos pendientes. Devuelve cuántos había."""
        with self._candado:
            self._en_turno = False
            pendientes, self._pendientes = self._pendientes, []
        for msg in pendientes:
            self._decir(msg)
        return len(pendientes)


_PALABRAS_SI = {"si", "dale", "confirmo", "hazlo", "claro", "ok", "okay", "listo", "yes", "sure", "afirmativo",
                "yeah", "yep", "confirm", "confirmed", "affirmative"}
_PALABRAS_NO = {"no", "cancela", "cancelar", "cancelalo", "negativo", "nada", "olvidalo", "espera", "para"}


def respuesta_confirmacion(texto):
    """«si», «no» o None (no está claro) para la respuesta a «¿Seguro que quieres…?».

    Acepta solo una confirmación inequívoca. Una frase que contiene otra orden no vale como sí.
    """
    from core.alucinaciones import normalizar
    plano = normalizar(texto or "")
    palabras = set(plano.split())
    hay_si = bool(palabras & _PALABRAS_SI) or plano == "de una"
    hay_no = bool(palabras & _PALABRAS_NO)
    if hay_si == hay_no:
        return None
    if hay_no:
        return "no"
    if plano == "de una" or (len(plano.split()) <= 4 and
            palabras <= _PALABRAS_SI | {"apagalo", "reinicialo", "suspendelo", "por", "favor"}):
        return "si"
    return None


MSG_CONFIRMACION_VENCIDA = "Se venció el tiempo para confirmar, así que no hice nada."


class Confirmacion:
    """Una acción peligrosa (apagar, reiniciar, suspender) esperando un «sí» dentro de una ventana.

    El temporizador arranca al terminar de decir la pregunta (`pedir`), no al hacerla: el STT del
    turno de respuesta ya se come 8-10 s. Lo que no sea un «sí» claro cancela (también lo ambiguo).
    """

    def __init__(self, ventana_s=18, reloj=time.time):
        self.ventana_s = ventana_s
        self._reloj = reloj
        self.accion = None
        self._vence = 0.0

    def pedir(self, accion):
        self.accion = accion
        self._vence = self._reloj() + self.ventana_s

    def pendiente(self):
        """Hay una pregunta abierta y aún dentro de la ventana."""
        return self.accion is not None and self._reloj() < self._vence

    def vencida(self):
        """Hay una pregunta que nadie contestó a tiempo (hay que avisar y descartarla)."""
        return self.accion is not None and self._reloj() >= self._vence

    def segundos_restantes(self):
        return max(0, int(self._vence - self._reloj()))

    def descartar(self):
        self.accion = None

    def resolver(self, texto):
        """(«si» | «no» | «vencida», acción) para la respuesta del usuario; cierra la pregunta."""
        accion, self.accion = self.accion, None
        if self._reloj() > self._vence:
            return "vencida", accion
        return (respuesta_confirmacion(texto) or "no"), accion


# --- ¿La frase quedó a medias? (para no cortar el turno en una pausa) ------------------------------
# Smart Turn se entrenó sobre todo en inglés: una pausa tras «recuérdame que el viernes de dos a
# cuatro de la tarde» le parece el final. El texto que Nemotron ya transcribió lo desmiente.
# Solo palabras con las que nadie termina una frase (no «es», «cómo», «sí»: «¿qué hora es?»).
CONECTORES_FINALES = {
    "que", "de", "del", "la", "el", "los", "las", "a", "al", "en", "y", "e", "o", "u", "ni",
    "para", "por", "con", "sin", "sobre", "hasta", "desde", "entre", "hacia", "mi", "mis", "tu", "tus",
    "su", "sus", "un", "una", "unos", "unas", "pero", "porque", "muy", "eh", "em", "osea", "entonces",
}
_RELLENO_INICIAL = {"por", "favor", "porfa", "bmo", "orion", "oriel", "oye", "hey", "bueno", "tambien"}
# Órdenes que solas no dicen nada: «recuérdame…», «abre…», «busca…».
ORDENES_SOLAS = {
    "recuerdame", "recuerda", "abre", "abreme", "pon", "ponme", "busca", "buscame", "dime", "cuentame",
    "muestrame", "anota", "anotame", "apunta", "agrega", "sube", "baja", "explicame", "oye", "mira",
}


def frase_incompleta(texto):
    """True si lo transcrito hasta ahora termina claramente a medias (hay que seguir escuchando)."""
    from core.alucinaciones import normalizar
    palabras = normalizar(texto or "").split()
    while palabras and palabras[0] in _RELLENO_INICIAL:
        palabras.pop(0)
    plano = " ".join(palabras)
    if not palabras:
        return False
    if re.search(r"\d\s*[x×*+÷/]\s*$", texto or "", re.I):
        return True
    if palabras[-1] in CONECTORES_FINALES:
        return True
    if all(p in ORDENES_SOLAS or p in _RELLENO_INICIAL for p in palabras):
        return True
    # «recuérdame que el viernes a las 2»: dijo el cuándo pero todavía no el qué.
    if palabras[0] in ("recuerdame", "anota", "anotame", "apunta") or plano.startswith("no me dejes olvidar"):
        from core.recordatorios import interpretar
        return not interpretar(texto).texto
    return False


class PreguntaAbierta:
    """BMO hizo una pregunta («¿Qué te recuerdo el viernes?», «¿Se la paso a Claude Code?») y la
    respuesta se escucha SIN wake word, una vez, dentro de `ventana_s`.

    `responder(texto)` devuelve lo que BMO dice a continuación (texto o None); puede abrir otra
    pregunta (las conversaciones de varios pasos se encadenan así). Sin respuesta a tiempo, se
    descarta en silencio.
    """

    def __init__(self, reloj=time.time):
        self._reloj = reloj
        self._responder = None
        self._vence = 0.0
        self.ventana_s = 0.0

    def abrir(self, responder, ventana_s=20.0):
        self._responder = responder
        self.ventana_s = float(ventana_s)
        self._vence = self._reloj() + self.ventana_s

    def pendiente(self):
        return self._responder is not None and self._reloj() < self._vence

    def vencida(self):
        return self._responder is not None and self._reloj() >= self._vence

    def descartar(self):
        self._responder = None

    def tomar(self):
        """La función que responde (y la pregunta queda cerrada), o None si no hay o se venció."""
        responder, self._responder = self._responder, None
        return responder if responder is not None and self._reloj() < self._vence else None


def es_eco(texto, dicho, umbral=0.6):
    """¿`texto` (lo que oyó el micrófono) es el asistente oyéndose a sí mismo por el parlante?

    Cuenta las palabras de 3+ letras de `texto` que están en lo que el asistente dijo (`dicho`, lista de
    frases): si son al menos `umbral`, es eco. Sin palabras largas no se decide por eco (None → False).
    """
    from core.alucinaciones import normalizar
    propias = [p for p in normalizar(texto or "").split() if len(p) > 2]
    if not propias:
        return False
    dichas = {p for frase in dicho for p in normalizar(frase or "").split()}
    return sum(p in dichas for p in propias) / len(propias) >= umbral


_CONECTOR_INICIAL = re.compile(r"^\W*(?:y\s+(?:luego|despu[eé]s|tambi[eé]n)?|luego|despu[eé]s|tambi[eé]n|adem[aá]s)\b[\s,]*",
                               re.IGNORECASE)


def sin_conector_inicial(texto):
    """«y préndeme el televisor» → «préndeme el televisor» (lo que se dijo mientras el asistente trabajaba)."""
    limpio = _CONECTOR_INICIAL.sub("", texto or "").strip()
    return limpio[:1].upper() + limpio[1:] if limpio else (texto or "").strip()


# --- ¿Es una orden que nadie supo atender? ---------------------------------------------------------
# Si ni los atajos ni el router encontraron tool, la frase cae en la charla, y el modelo de charla
# (Tiny Aya) contesta como si la hubiera hecho o inventa («abre spotify y pon algo», log del 12-dic)
# aunque su prompt diga que no. Si la frase empieza con un verbo de orden, se dice «no entendí» sin LLM.
# Fuera: «dime», «cuéntame», «explícame», «busca» (piden hablar o tienen su atajo) y «para» / «mira».
_VERBOS_ORDEN = re.compile(
    r"^(?:abre|abreme|abrir|cierra|cierrame|cerrar|sierra|pon|ponme|ponle|prende|prendeme|enciende|"
    r"enciendeme|apaga|apagame|sube|subele|baja|bajale|reproduce|reproduceme|tocame|manda|mandale|"
    r"envia|enviale|llama|llamale|activa|desactiva|quita|quitame|borra|borrame|elimina|silencia|pausa|"
    r"minimiza|maximiza|ejecuta|instala|desinstala|reinicia|suspende)\b")
_RELLENO_ORDEN = re.compile(r"^(?:(?:oye|hey|bmo|vimo|bimo|ori[oó]n|oriel|uriel|bueno|ok|ya|ahora|por favor|porfa)\s+)*")
# Tras «podrías / puedes» la orden va en infinitivo («¿me puedes prender el ventilador?»); sin ese prefijo
# un infinitivo no es orden («poner música me relaja»).
_PEDIDO = re.compile(r"^(?:me\s+|nos\s+)?(?:podrias|puedes|quiero que|necesito que)\s+(?:me\s+|le\s+|lo\s+|la\s+)?")
_INFINITIVOS = re.compile(
    r"^(?:abrir|cerrar|poner|prender|encender|apagar|subir|bajar|reproducir|tocar|mandar|enviar|llamar|"
    r"activar|desactivar|quitar|borrar|eliminar|silenciar|pausar|minimizar|maximizar|ejecutar|instalar|"
    r"desinstalar|reiniciar|suspender)(?:me|le|lo|la|les|los|las)?\b")

MSG_ORDEN_NO_ENTENDIDA = "No entendí bien qué quieres que haga. ¿Me lo dices con otras palabras?"


def parece_orden(texto):
    """True si `texto` empieza (tras «oye», «por favor», «podrías»…) con un verbo de orden."""
    from core.alucinaciones import normalizar
    plano = _RELLENO_ORDEN.sub("", normalizar(texto or ""))
    pedido = _PEDIDO.match(plano)
    if pedido:
        resto = plano[pedido.end():]
        return bool(_VERBOS_ORDEN.match(resto) or _INFINITIVOS.match(resto))
    return bool(_VERBOS_ORDEN.match(plano))
