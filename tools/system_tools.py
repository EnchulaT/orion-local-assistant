"""Herramientas del sistema para be-more-agent: hora, cálculo, batería, timers y control del SO."""
import os
import ast
import operator
import datetime
import threading
import subprocess
from tools.registry import register_tool

# --- 1. GET_TIME ---

GET_TIME_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_time",
        "description": "Get the current time on this device.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

def handle_get_time(args=None, context=None):
    now_dt = datetime.datetime.now()
    hour_12 = now_dt.strftime("%I:%M").lstrip("0") or "12:00"
    hour_24 = now_dt.hour
    if 0 <= hour_24 < 6:
        franja = "de la madrugada"
    elif 6 <= hour_24 < 12:
        franja = "de la mañana"
    elif 12 <= hour_24 < 19:
        franja = "de la tarde"
    else:
        franja = "de la noche"
    return f"TIME_RESULT::Son las {hour_12} {franja}."

register_tool(
    "get_time",
    GET_TIME_SCHEMA,
    handle_get_time,
    aliases=["check_time", "time", "clock", "current_time", "whats_the_time"]
)


# --- 2. CALCULATE ---

CALCULATE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "calculate",
        "description": (
            "Evaluate a plain arithmetic expression. Convert the "
            "user's question into numbers and + - * / // % ** only, "
            "never compute the answer yourself."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Arithmetic expression, e.g. '542*3'.",
                }
            },
            "required": ["expression"],
        },
    },
}

def safe_eval_math(expr):
    """Evalúa una expresión aritmética simple sin usar eval() crudo."""
    ops = {
        ast.Add: operator.add, ast.Sub: operator.sub,
        ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
    }

    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return ops[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported expression")

    if not expr:
        raise ValueError("Empty expression")
    tree = ast.parse(str(expr), mode="eval")
    return _eval(tree.body)

def handle_calculate(args=None, context=None):
    args = args or {}
    value = args.get("expression") or args.get("query") or args.get("value")
    try:
        result = safe_eval_math(value)
        return f"CALC_RESULT::Eso es igual a {result}."
    except Exception as e:
        return f"CALC_ERROR::{e}"

register_tool(
    "calculate",
    CALCULATE_SCHEMA,
    handle_calculate,
    aliases=["math", "compute", "calc", "solve", "arithmetic", "do_math"]
)


# --- 3. BATTERY_STATUS ---

BATTERY_SCHEMA = {
    "type": "function",
    "function": {
        "name": "battery_status",
        "description": "Check the remaining battery charge. Safe and read-only.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

def handle_battery_status(args=None, context=None):
    base = "/sys/class/power_supply"
    try:
        if not os.path.exists(base):
            return "BATTERY_RESULT::No encontré el subsistema de energía en este equipo."
        bat_dirs = sorted(d for d in os.listdir(base) if d.upper().startswith("BAT"))
        if not bat_dirs:
            return "BATTERY_RESULT::No encontré ninguna batería en este sistema."
        bat = bat_dirs[0]
        with open(os.path.join(base, bat, "capacity")) as f:
            capacity = f.read().strip()
        status = "unknown"
        try:
            with open(os.path.join(base, bat, "status")) as f:
                status = f.read().strip().lower()
        except Exception:
            pass
        status_es = {
            "charging": "cargando",
            "discharging": "descargando",
            "full": "llena",
            "not charging": "sin cargar",
            "unknown": "estado desconocido",
        }.get(status, status)
        return f"BATTERY_RESULT::La batería está al {capacity} por ciento, actualmente {status_es}."
    except Exception as e:
        return f"BATTERY_RESULT::No pude leer el estado de la batería: {e}"

register_tool(
    "battery_status",
    BATTERY_SCHEMA,
    handle_battery_status,
    aliases=["battery", "check_battery", "power_level", "battery_level", "power_remaining", "charge_level"]
)


# --- 4. SET_TIMER ---

SET_TIMER_SCHEMA = {
    "type": "function",
    "function": {
        "name": "set_timer",
        "description": (
            "Set a countdown timer that will speak an alert when it "
            "finishes. Convert whatever duration the user says "
            "(minutes, seconds, hours) into total seconds."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "seconds": {
                    "type": "integer",
                    "description": "Total duration in seconds, e.g. 600 for 10 minutes.",
                },
                "label": {
                    "type": "string",
                    "description": "Short description of what the timer is for, e.g. 'pasta'. Optional.",
                },
            },
            "required": ["seconds"],
        },
    },
}

def format_duration(seconds):
    """Convierte segundos a una frase corta en español para la confirmación hablada."""
    seconds = int(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hora" + ("s" if hours != 1 else ""))
    if minutes:
        parts.append(f"{minutes} minuto" + ("s" if minutes != 1 else ""))
    if secs and not hours:
        parts.append(f"{secs} segundo" + ("s" if secs != 1 else ""))
    if not parts:
        parts.append(f"{seconds} segundos")
    if len(parts) == 1:
        return parts[0]
    return " y ".join([", ".join(parts[:-1]), parts[-1]])

def handle_set_timer(args=None, context=None):
    args = args or {}
    seconds = args.get("seconds")
    label = args.get("label")
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        return "TIMER_ERROR::No entendí cuánto tiempo poner."
    if seconds <= 0:
        return "TIMER_ERROR::La duración debe ser mayor a cero."
    if seconds > 6 * 3600:
        return "TIMER_ERROR::Ese timer es demasiado largo (máximo 6 horas)."

    label = (label or "").strip() or None

    def _fire():
        msg = f"¡Se acabó el timer{f' de {label}' if label else ''}!"
        if context is not None and hasattr(context, "avisos"):
            context.avisos.avisar(msg)  # espera si BMO está en medio de un turno
        elif context and hasattr(context, "tts_queue") and hasattr(context, "tts_queue_lock"):
            with context.tts_queue_lock:
                context.tts_queue.append(msg)
            if hasattr(context, "play_sound") and hasattr(context, "get_random_sound"):
                from pathlib import Path
                ack_dir = str(Path(__file__).resolve().parent.parent / "sounds" / "ack_sounds")
                context.play_sound(context.get_random_sound(ack_dir))
        else:
            print(f"[TIMER ALERT] {msg}", flush=True)

    timer = threading.Timer(seconds, _fire)
    timer.daemon = True
    timer.start()

    human = format_duration(seconds)
    label_txt = f" para {label}" if label else ""
    return f"TIMER_RESULT::Listo, timer{label_txt} de {human} en marcha."

register_tool(
    "set_timer",
    SET_TIMER_SCHEMA,
    handle_set_timer,
    aliases=["timer", "countdown", "alarm", "temporizador", "cronometro", "alarma", "avisame"]
)


# --- 5. SYSTEM CONTROLS (SHUTDOWN / REBOOT / SUSPEND) ---

SYSTEM_SHUTDOWN_SCHEMA = {
    "type": "function",
    "function": {
        "name": "system_shutdown",
        "description": (
            "Shut down the computer. DESTRUCTIVE. Only call when the "
            "user clearly and explicitly asks to shut down / turn off "
            "the machine. The system will ask the user to confirm "
            "before this actually runs."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

SYSTEM_REBOOT_SCHEMA = {
    "type": "function",
    "function": {
        "name": "system_reboot",
        "description": (
            "Restart the computer. DESTRUCTIVE. Only call when the "
            "user clearly and explicitly asks to restart/reboot the "
            "machine. The system will ask the user to confirm before "
            "this actually runs."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

SYSTEM_SUSPEND_SCHEMA = {
    "type": "function",
    "function": {
        "name": "system_suspend",
        "description": (
            "Suspend/sleep the computer. DESTRUCTIVE. Only call when "
            "the user clearly and explicitly asks to suspend/sleep the "
            "machine. The system will ask the user to confirm before "
            "this actually runs."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

def handle_system_confirmation(action_name):
    return lambda args=None, context=None: f"CONFIRM_ACTION::{action_name}"

register_tool(
    "system_shutdown",
    SYSTEM_SHUTDOWN_SCHEMA,
    handle_system_confirmation("system_shutdown"),
    aliases=["shutdown", "power_off", "turn_off", "poweroff", "shut_down", "halt"]
)

register_tool(
    "system_reboot",
    SYSTEM_REBOOT_SCHEMA,
    handle_system_confirmation("system_reboot"),
    aliases=["reboot", "restart", "reset_system", "restart_computer"]
)

register_tool(
    "system_suspend",
    SYSTEM_SUSPEND_SCHEMA,
    handle_system_confirmation("system_suspend"),
    aliases=["suspend", "sleep", "standby", "go_to_sleep", "sleep_mode", "hibernate"]
)

def execute_confirmed_system_action(action_name):
    """Ejecuta una acción destructiva del sistema previamente confirmada."""
    commands = {
        "system_shutdown": ["systemctl", "poweroff"],
        "system_reboot": ["systemctl", "reboot"],
        "system_suspend": ["systemctl", "suspend"],
    }
    messages = {
        "system_shutdown": "Listo, apagando el sistema. ¡Chao!",
        "system_reboot": "Listo, reiniciando ahora.",
        "system_suspend": "Listo, entrando en suspensión.",
    }
    cmd = commands.get(action_name)
    if not cmd:
        return "No reconozco esa acción del sistema."
    try:
        subprocess.Popen(cmd)
        return messages[action_name]
    except Exception as e:
        print(f"[SYSTEM ACTION ERROR] {action_name}: {e}", flush=True)
        return (f"No pude hacerlo ({e}). Esto suele indicar que la sesión "
                f"actual no tiene permisos de polkit para ejecutar "
                f"'{' '.join(cmd)}' sin contraseña.")
