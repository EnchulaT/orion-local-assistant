"""Mejoras sobre herramientas base del sistema: math seguro ampliado y atajos determinísticos precisos."""
import ast
import math
import operator
import re

from tools.registry import register_tool
from tools.system_tools import (
    BATTERY_SCHEMA,
    CALCULATE_SCHEMA,
    GET_TIME_SCHEMA,
    handle_battery_status,
    handle_get_time,
)

_ALLOWED_FUNCS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
    "round": round,
    "pow": pow,
    "floor": math.floor,
    "ceil": math.ceil,
}

_ALLOWED_CONSTS = {
    "pi": math.pi,
    "e": math.e,
}

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _normalize_math_expr(expr):
    s = str(expr or "").strip()
    if not s:
        raise ValueError("Empty expression")
    s = s.replace("×", "*").replace("÷", "/").replace(",", ".")
    s = s.replace("^", "**")
    s = re.sub(r"√\s*\(([^)]+)\)", r"sqrt(\1)", s)
    s = re.sub(r"√\s*(\d+(?:\.\d+)?)", r"sqrt(\1)", s)
    # Algunos modelos chicos anteponen "**" por error al inicio ("**sqrt(1750)")
    s = re.sub(r"^\*\*\s*(?=[a-zA-Z0-9(])", "", s)
    return s


def safe_eval_math_ext(expr):
    """Evalúa expresiones aritméticas y funciones matemáticas comunes de forma segura."""
    normalized = _normalize_math_expr(expr)
    tree = ast.parse(normalized, mode="eval")

    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name) and node.id in _ALLOWED_CONSTS:
            return _ALLOWED_CONSTS[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
            return _BINARY_OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = _ALLOWED_FUNCS.get(node.func.id)
            if fn is None or node.keywords:
                raise ValueError(f"Unsupported function: {node.func.id}")
            args = [_eval(a) for a in node.args]
            return fn(*args)
        raise ValueError("Unsupported expression")

    return _eval(tree.body)


def _format_number_for_speech(value):
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite result")
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def handle_calculate_ext(args=None, context=None):
    args = args or {}
    value = args.get("expression") or args.get("query") or args.get("value")
    try:
        result = safe_eval_math_ext(value)
        return f"CALC_RESULT::Eso es igual a {_format_number_for_speech(result)}."
    except Exception as e:
        return f"CALC_ERROR::{e}"


_ENHANCED_CALC_SCHEMA = {
    "type": "function",
    "function": {
        "name": "calculate",
        "description": (
            "Evaluate an arithmetic or math expression. Supports + - * / // % ** "
            "and functions like sqrt(), sin(), cos(), log(), abs(), round(), pi, e. "
            "Never compute the answer yourself."
        ),
        "parameters": CALCULATE_SCHEMA["function"]["parameters"],
    },
}

register_tool(
    "calculate",
    _ENHANCED_CALC_SCHEMA,
    handle_calculate_ext,
    aliases=["math", "compute", "calc", "solve", "arithmetic", "do_math"],
)

register_tool(
    "get_time",
    GET_TIME_SCHEMA,
    handle_get_time,
    aliases=["check_time", "time", "clock", "current_time", "whats_the_time"],
    patterns=[
        r"^[¿¡\s]*(?:(?:oye|hey|hola)[,\s]+)?(?:bmo[,\s]+)?(?:dime\s+)?qu[eé]\s+hora\s+(?:es|tienes|son)\b[?!.\s]*$",
        r"^[¿¡\s]*(?:(?:oye|hey|hola)[,\s]+)?(?:bmo[,\s]+)?dime\s+la\s+hora\b[?!.\s]*$",
        r"^\s*what\s+time\s+is\s+it[?!.\s]*$",
    ],
)

register_tool(
    "battery_status",
    BATTERY_SCHEMA,
    handle_battery_status,
    aliases=["battery", "check_battery", "power_level", "battery_level", "power_remaining", "charge_level"],
    patterns=[
        r"^[¿¡\s]*(?:(?:oye|hey|hola)[,\s]+)?(?:bmo[,\s]+)?(?:cu[aá]nta|qu[eé]|c[oó]mo\s+est[aá](?:\s+el)?)\s+(?:nivel\s+de\s+)?bater[ií]a\b.*$",
        r"^\s*how\s+much\s+battery\b.*$",
    ],
)
