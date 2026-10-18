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
