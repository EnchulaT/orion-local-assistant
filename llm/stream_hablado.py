"""Del stream del LLM a la voz: dice la respuesta por frases mientras llega, o junta los tool calls.

Recibe `ctx` (la instancia de BotGUI), como audio/fast_*: usa su vista, la cola del TTS
(`tts_queue`), `interrupted`, `thinking_sound_active`, `set_state` y `_say`.
"""
import re
import threading

from core.latency import marcar
from core.state import BotStates
from core.text_split import dividir_para_tts
from llm.llamadas_texto import llamada_en_texto

_TIENE_LETRAS = re.compile(r"[a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ]")
PEDIR_REPETIR = "Perdón, no te entendí bien. ¿Me lo repites?"


class PuenteHablado:
    """Temporizador de la frase puente de un turno: dispara si el LLM aún no habló ni pidió tools."""

    def __init__(self, ctx, segundos):
        self.ctx = ctx
        self._hablo = threading.Event()
        self._tools = threading.Event()
        self._timer = threading.Timer(segundos, self._disparar)
        self._timer.daemon = True

    def iniciar(self):
        self._timer.start()

    def hablo(self):
        self._hablo.set()
        self._timer.cancel()

    def hay_tools(self):
        self._tools.set()

    def cancelar(self):
        self._timer.cancel()

    def _disparar(self):
        if self._hablo.is_set() or self._tools.is_set() or self.ctx.interrupted.is_set():
            return
        self.ctx._decir_frase_puente()


def encolar_frase(ctx, frase):
    """Manda una frase a la cola del TTS (si tiene algo pronunciable)."""
    frase = frase.strip()
    if frase and _TIENE_LETRAS.search(frase):
        with ctx.tts_queue_lock:
            ctx.tts_queue.append(frase)


def consumir_stream(ctx, stream, tools_arg=None, tools_conocidas=(), puente=None,
                    primeras_palabras=6, filtro=None):
    """Recorre el stream del LLM. Devuelve (tool_calls, None) si el modelo pidió tools, o
    (None, texto_completo) si habló. Con tools activas no habla hasta cerrar la primera frase, para
    no decir texto suelto si al final el modelo pide un tool. `filtro` (core/estilo.FiltroFrases) decide
    qué frases se dicen; las que no, tampoco quedan en el texto devuelto (ni en la memoria)."""
    completo = ""
    pendiente = ""
    tool_calls = []
    hablando = False

    def decir(frases, separador):
        """Muestra y encola frases; la primera vez pasa a SPEAKING y avisa al puente."""
        nonlocal hablando
        ctx.thinking_sound_active.clear()
        if not hablando:
            ctx.set_state(BotStates.SPEAKING, "Hablando...")
            ctx.vista.inicio_respuesta()
            hablando = True
            if puente is not None:
                puente.hablo()
        for frase in frases:
            ctx.vista.respuesta(frase + separador)
            encolar_frase(ctx, frase)

    def filtrar(frases):
        nonlocal completo
        if filtro is None:
            return frases
        salen = []
        for frase in frases:
            if filtro.pasa(frase):
                salen.append(frase)
            else:
                print(f"[ESTILO] No digo: {frase.strip()!r}", flush=True)
                completo = completo.replace(frase, "", 1)
        return salen

    cortado = False
    for chunk in stream:
        if ctx.interrupted.is_set():
            break
        cortado = chunk.get("done_reason") == "length"
        msg = chunk.get("message") or {}
        if msg.get("content") or msg.get("tool_calls"):
            marcar(ctx, "llm_primer_token")
        if msg.get("tool_calls"):
            tool_calls.extend(msg["tool_calls"])
            if puente is not None:
                puente.hay_tools()
        contenido = msg.get("content") or ""
        if not contenido or tool_calls:
            continue
        completo += contenido
        frases, pendiente = dividir_para_tts(pendiente + contenido, not hablando, primeras_palabras)
        frases = filtrar(frases)
        if frases:
            decir(frases, " ")
        elif not tools_arg and not hablando:
            ctx.thinking_sound_active.clear()

    if tool_calls:
        return tool_calls, None

    # Granite a veces escribe la llamada como texto («que_sabes_de_mi{}»): se ejecuta como llamada
    # en vez de leerla en voz alta («quesabesdemi», 2026-12-03).
    if not hablando:
        escrita = llamada_en_texto(completo, tools_arg or tools_conocidas)
        if escrita and tools_arg:
            print(f"[TOOLS] Llamada escrita como texto: {completo.strip()!r} -> {escrita[0]}", flush=True)
            return [{"function": {"name": escrita[0], "arguments": escrita[1]}}], None
        if escrita:
            # Sin tools (p. ej. tras la guarda de evidencia) no hay a quién pasársela.
            print(f"[TOOLS] Llamada escrita como texto sin tools: {completo.strip()!r}; se pide repetir.",
                  flush=True)
            pendiente = completo = PEDIR_REPETIR

    resto = pendiente.strip()
    if cortado and hablando and resto:
        # Llegó al techo de num_predict a media frase (2026-12-06 terminó diciendo «3»): lo que
        # quedó sin cerrar no se dice ni se guarda.
        print(f"[LLM] Respuesta cortada por num_predict; no digo el pedazo final {resto!r}.", flush=True)
        completo = completo[:len(completo) - len(pendiente)]
        resto = ""
    if resto and not ctx.interrupted.is_set() and filtrar([resto]):
        decir([resto], "")

    if not hablando and not ctx.interrupted.is_set():
        ctx._say("...", log_as_assistant=False)
        completo = "..."
    elif hablando:
        ctx.vista.fin_respuesta()
    return None, completo.strip()
