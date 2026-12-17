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


_ESTADOS = {"pendiente": "esperando su turno", "esperando": "esperando a que ocurra lo que pediste",
            "en curso": "en marcha", "hecho": "terminado", "falló": "falló", "cancelado": "cancelado",
            "descartado": "con el resultado descartado", "revisar": "interrumpido, hay que revisarlo"}


def _cola(context):
    return getattr(context, "trabajos", None)


@tool(descripcion="Read the status of the user's last background task",
      frases=["cómo van mis encargos", "cómo va mi encargo", "estado de mis encargos", "ya terminaste mi encargo"])
def estado_trabajos(context=None):
    cola = _cola(context)
    if not cola:
        return "La cola de trabajos no está disponible."
    activos = cola.activos("encargo")
    if len(activos) > 1:
        return "Tienes " + str(len(activos)) + " encargos activos: " + "; ".join(
            f"el {t['id']} está {_ESTADOS[t['estado']]}" for t in activos) + "."
    actual = activos[0] if activos else next((t for t in cola.recientes(80) if t["tipo"] == "encargo"), None)
    if not actual:
        return "No veo encargos recientes."
    msg = f"Tu encargo {actual['id']} está {_ESTADOS.get(actual['estado'], actual['estado'])}."
    return msg + (" Puedes ver el resultado en el tablero." if actual["estado"] == "hecho" else "")


def _referencia(args):
    """«cancela el encargo 5» → 5; «cancela el último encargo» → «ultimo»; sin nada → None (el único activo)."""
    a = args or {}
    if str(a.get("id") or "").isdigit():
        return int(a["id"])
    return "ultimo" if a.get("ref") else None


def _elegir(cola, args):
    caso, valor = cola.resolver(_referencia(args))
    if caso == "no_existe":
        return None, f"No encuentro el encargo {valor}."
    if caso == "ninguno":
        return None, "No tienes encargos activos."
    if caso == "varios":
        return None, ("Tienes varios encargos activos: " + "; ".join(f"el {t['id']} está {_ESTADOS[t['estado']]}" for t in valor)
                      + ". Dime el número del que quieres cancelar.")
    return valor, None


def handle_cancelar_encargo(args=None, context=None):
    """R03: detener lo que no ha empezado, o descartar el resultado de lo que ya corre; nunca adivina cuál."""
    cola = _cola(context)
    if not cola:
        return "SAY::La cola de trabajos no está disponible."
    t, motivo = _elegir(cola, args)
    if t is None:
        return "SAY::" + motivo
    r = cola.cancelar_detallado(t["id"])["resultado"]
    return "SAY::" + {
        "detenido": f"Listo, cancelé el encargo {t['id']}; no había empezado y no va a correr.",
        "descartado": (f"El encargo {t['id']} ya estaba en marcha y no puedo frenarlo a la mitad. "
                       "Descarto su resultado y no te lo voy a decir."),
        "terminado": f"El encargo {t['id']} ya terminó, así que no hay nada que cancelar. Si quieres descarto su resultado.",
        "ya_cancelado": f"El encargo {t['id']} ya estaba cancelado.",
        "no_existe": f"No encuentro el encargo {t['id']}.",
    }[r]


def handle_descartar_encargo(args=None, context=None):
    """R03: tira el resultado de un encargo ya terminado (no lo dice ni lo guarda)."""
    cola = _cola(context)
    if not cola:
        return "SAY::La cola de trabajos no está disponible."
    t, motivo = _elegir(cola, args)
    if t is None:
        return "SAY::" + motivo
    if cola.descartar_resultado(t["id"]):
        return f"SAY::Listo, descarté el resultado del encargo {t['id']}."
    return (f"SAY::El encargo {t['id']} está {_ESTADOS.get(t['estado'], t['estado'])}; solo puedo descartar el "
            "resultado de uno que ya terminó." if t["estado"] in cola.ACTIVOS else
            f"SAY::El encargo {t['id']} no tiene un resultado que descartar.")


_ID = (r"(?:\s+(?:n[uú]mero\s+|#)?(?P<id>\d+))?")
_PRE = r"^\W*(?:(?:oye|bmo|ori[oó]n|oriel)\W+)*(?:por\s+favor\W+)?"
_ENCARGO = r"(?:el|mi|ese|este)\s+(?P<ref>[uú]ltimo\s+)?encargo" + _ID + r"\W*$"
_ESQ = {"type": "object", "properties": {
    "id": {"type": "string", "description": "Task number, only if the user said one."},
    "ref": {"type": "string", "description": "'ultimo' if the user said the last one."}}}
register_tool("cancelar_encargo", {"type": "function", "function": {
    "name": "cancelar_encargo", "description": "Cancels one of the user's background tasks (by number, or the last one).",
    "parameters": _ESQ}}, handle_cancelar_encargo,
    aliases=["cancelar_trabajo"], patterns=[_PRE + r"(?:cancela|det[eé]n|detene|para|olvida)\s+" + _ENCARGO])
register_tool("descartar_encargo", {"type": "function", "function": {
    "name": "descartar_encargo", "description": "Throws away the result of a finished background task.",
    "parameters": _ESQ}}, handle_descartar_encargo,
    patterns=[_PRE + r"descarta\s+" + _ENCARGO,
              _PRE + r"descarta\s+el\s+resultado\s+del\s+(?P<ref>[uú]ltimo\s+)?encargo" + _ID + r"\W*$"])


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


def _monitor_descargas(context):
    centro = getattr(context, "centro_avisos", None)
    return next((m for m in getattr(centro, "monitores", ()) if getattr(m, "origen", "") == "descargas"), None)


def _esperar_descarga(tarea, cola, context):
    """R02: no promete lo que no puede cumplir. Solo deja el encargo esperando si hay cola, el monitor de
    descargas está encendido y está claro de qué descarga se trata."""
    from core.descargas import evento_de
    mon = _monitor_descargas(context)
    if cola is None or not hasattr(cola, "agregar_condicionado"):
        return "SAY::No puedo dejarte un aviso para después: la cola de trabajos no está disponible."
    if mon is None:
        return ("SAY::No puedo avisarte cuando termine una descarga: el monitor de descargas está apagado. "
                "Se prende con la opción monitores activos.")
    caso, d = mon.resolver(tarea)
    if caso == "ninguna":
        return "SAY::No veo ninguna descarga en curso, así que no tengo de qué avisarte."
    if caso == "varias":
        nombres = ", ".join(x["nombre"] for x in d)
        return f"SAY::Veo varias descargas: {nombres}. ¿De cuál te aviso?"
    cola.agregar_condicionado("encargo", f"avisar que terminó la descarga de {d['nombre']}",
                              evento_de(d["id"]), clave=f"encargo-descarga:{d['id']}")
    return f"SAY::Listo, te aviso cuando termine la descarga de {d['nombre']}."


def handle_encargar(args=None, context=None):
    tarea = ((args or {}).get("tarea") or "").strip(" ,.;:¿?¡!")
    cfg = getattr(context, "config", None) or {}
    if not cfg.get("encargar_activo", True):
        return "SAY::Ahora no puedo encargarme de cosas en segundo plano."
    if not tarea:
        return "SAY::¿De qué me encargo?"
    cola = getattr(context, "trabajos", None)
    if _CUANDO_DESCARGA.search(tarea):
        return _esperar_descarga(tarea, cola, context)
    if cola:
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
