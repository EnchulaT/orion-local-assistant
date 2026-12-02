"""Carga y persistencia del historial de conversación (memory.json)."""
import json
import os


def load_chat_history(memory_file, system_prompt):
    """Carga el historial guardado y resincroniza el mensaje de sistema con
    `system_prompt` actual (ver nota original en agent.py: sin esto, un
    memory.json viejo deja al modelo pegado a instrucciones obsoletas)."""
    if os.path.exists(memory_file):
        try:
            with open(memory_file, "r") as f:
                history = json.load(f)
            if isinstance(history, list) and history and history[0].get("role") == "system":
                history[0] = {"role": "system", "content": system_prompt}
                return history
        except Exception:
            pass
    return [{"role": "system", "content": system_prompt}]


def save_chat_history(memory_file, permanent_memory, session_memory):
    """Guarda el mensaje de sistema más los últimos 10 turnos de conversación."""
    full = permanent_memory + session_memory
    conv = full[1:]
    if len(conv) > 10:
        conv = conv[-10:]
    with open(memory_file, "w") as f:
        json.dump([full[0]] + conv, f, indent=4)


def contexto_reciente(session_memory, max_turns):
    """Últimos `max_turns` turnos COMPLETOS (usuario + respuesta del asistente).

    Los turnos que ejecutan una herramienta guardan solo el mensaje del usuario
    (la respuesta se dice con SAY:: y no se registra). Si esos mensajes huérfanos
    entraran al contexto, un modelo de 3B los tomaría como ejemplos y copiaría sus
    argumentos (caso real: una pregunta de cocina terminó en `open_youtube` con
    "Bad Bunny", copiado de un comando de 4 turnos atrás)."""
    if max_turns <= 0:
        return []
    validos = [
        m for m in session_memory
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    pares = []
    for actual, siguiente in zip(validos, validos[1:]):
        if actual["role"] == "user" and siguiente["role"] == "assistant":
            pares.append((actual, siguiente))
    return [m for par in pares[-max_turns:] for m in par]
