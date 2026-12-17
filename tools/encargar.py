"""«Encárgate de ver cuánto disco me queda»: le pasa la tarea a un modelo más grande que trabaja en segundo
plano (core/trabajador.py, herramientas de solo lectura) y, al terminar, avisa con el ding-dong y dice
el resultado (`context.avisos.avisar`, que espera a que acabe el turno en curso).

Un encargo a la vez. Con llama.cpp el trabajador corre en su propio llama-server
(`llm/llamacpp.servidor_trabajador`), que se apaga al terminar para soltar la RAM.
"""
import os
import re
import threading

from tools.decorator import tool
from tools.registry import register_tool

_estado = {"hilo": None}


@tool(descripcion="Read the status of the user's last background task",
      frases=["cómo van mis encargos", "cómo va mi encargo", "estado de mis encargos", "ya terminaste mi encargo"])
def estado_trabajos(context=None):
    cola = getattr(context, "trabajos", None)
    if not cola:
        return "La cola de trabajos no está disponible."
    actual = next((t for t in cola.recientes(80) if t["tipo"] == "encargo"), None)
    if not actual:
        return "No veo encargos recientes."
    return {"pendiente": "Tu último encargo está pendiente.", "en curso": "Sigo trabajando en tu encargo.",
            "hecho": "Tu último encargo terminó. Podés ver el resultado en el tablero.",
            "falló": "No pude completar tu último encargo."}[actual["estado"]]


def _como_dict(msg):
    if isinstance(msg, dict):
        return msg
    llamadas = [{"function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in (getattr(msg, "tool_calls", None) or [])]
    return {"content": getattr(msg, "content", "") or "", "tool_calls": llamadas}


def preparar_chat(cfg):
    """(chat(messages, tools) -> mensaje, cerrar()) según el backend y `encargar_modelo`."""
    modelo = cfg.get("encargar_modelo") or ""
    opciones = {"temperature": 0.2, "num_predict": 300}
    if cfg.get("llm_backend") == "llamacpp" and modelo.endswith(".gguf") and os.path.isfile(modelo):
        from llm import llamacpp
        srv = llamacpp.servidor_trabajador(cfg)
        return (lambda m, t: _como_dict(srv.chat(messages=m, tools=t, options=opciones)["message"]),
                srv.detener)
    from llm.client import ollama_chat_safe
    nombre = cfg.get("text_model") if (not modelo or modelo.endswith(".gguf")) else modelo

    def chat(m, t):
        r = ollama_chat_safe(model=nombre, messages=m, tools=t, stream=False, options=opciones)
        return _como_dict(r["message"] if isinstance(r, dict) else r.message)
    return chat, (lambda: None)


def _trabajar_y_avisar(tarea, cfg, avisar):
    from core.trabajador import trabajar
    chat, cerrar = preparar_chat(cfg)
    try:
        texto = trabajar(tarea, chat, max_pasos=int(cfg.get("encargar_max_pasos") or 6))
        avisar(f"Ya terminé lo que me encargaste. {texto}" if texto else
               "Terminé lo que me encargaste, pero no me quedó nada claro que decirte.")
    except Exception as e:
        print(f"[ENCARGO] Falló: {e}", flush=True)
        avisar("No pude terminar lo que me encargaste.")
    finally:
        try:
            cerrar()
        except Exception:
            pass


# G07/G16: «avísame cuando termine la descarga» espera el evento en vez de correr ya.
_CUANDO_DESCARGA = re.compile(r"\bcuando\s+(?:termine|acabe|finalice|se\s+(?:complete|acabe|termine))\s+"
                              r"(?:la|las|esa|esta|mi)\s+descargas?\b", re.I)


def handle_encargar(args=None, context=None):
    tarea = ((args or {}).get("tarea") or "").strip(" ,.;:¿?¡!")
    cfg = getattr(context, "config", None) or {}
    if not cfg.get("encargar_activo", True):
        return "SAY::Ahora no puedo encargarme de cosas en segundo plano."
    if not tarea:
        return "SAY::¿De qué me encargo?"
    cola = getattr(context, "trabajos", None)
    if cola:
        if _CUANDO_DESCARGA.search(tarea) and hasattr(cola, "agregar_condicionado"):
            cola.agregar_condicionado("encargo", _CUANDO_DESCARGA.sub("", tarea).strip(" ,.") or
                                      "avisar que la descarga terminó", "descarga_termino")
            return "SAY::Listo, te aviso cuando termine la descarga."
        cola.agregar("encargo", tarea)
        return "SAY::Dale, me encargo y te aviso."
    if "trabajos_db" in cfg:
        return "SAY::La cola de trabajos no está disponible."
    if _estado["hilo"] is not None and _estado["hilo"].is_alive():
        return "SAY::Todavía estoy con lo que me pediste antes. Te aviso cuando acabe."
    avisos = getattr(context, "avisos", None)
    avisar = avisos.avisar if avisos is not None else (lambda msg: print(f"[ENCARGO] {msg}", flush=True))
    print(f"[ENCARGO] Tarea: {tarea!r}", flush=True)
    hilo = threading.Thread(target=_trabajar_y_avisar, args=(tarea, cfg, avisar), daemon=True, name="encargo")
    _estado["hilo"] = hilo
    hilo.start()
    return "SAY::Dale, me encargo y te aviso."


register_tool(
    "encargar",
    {"type": "function", "function": {
        "name": "encargar",
        "description": ("Hands a task to a background helper that checks the computer (disk space, RAM, heavy "
                        "processes, network, big files, reminders, memory) and reports back later."),
        "parameters": {"type": "object", "properties": {
            "tarea": {"type": "string", "description": "The task, in the user's words."}},
            "required": ["tarea"]}}},
    handle_encargar,
    aliases=["delegar", "encargo", "background_task"],
    patterns=[r"\b(?:enc[aá]rgate|encargarte)\s+de\s+(?P<tarea>.+)",
              r"^\W*(?:(?:oye|bmo|ori[oó]n|oriel)\W+)*(?P<tarea>(?:av[ií]same|d[ií]melo|av[ií]same)\s+cuando\s+"
              r"(?:termine|acabe|finalice|se\s+(?:complete|acabe|termine))\s+(?:la|las|esa|esta|mi)\s+descargas?)\W*$",
              r"^\W*(?:(?:oye|bmo|vimo|ori[oó]n|oriel)\W+)*(?:podr[ií]as\s+|puedes\s+)?(?P<tarea>(?:revisa|averigua|mira|fíjate|fijate)"
              r"\b.+?)\s*,?\s+y\s+(?:luego\s+|despu[eé]s\s+)?me\s+(?:avisas|cuentas|dices)\b.*"],
)
