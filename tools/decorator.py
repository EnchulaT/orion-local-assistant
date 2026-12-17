"""Decorador @tool: capa fina sobre register_tool().

Un tool completo:

    from tools import tool

    @tool(
        descripcion="Abre la página de la Univalle",
        frases=["abre univalle", "abre la página de la univalle"],
    )
    def abrir_univalle():
        webbrowser.open("https://www.univalle.edu.co")
        return "Listo, abrí la página de la Univalle."

Lo que la función devuelve es lo que BMO dice en voz alta (se envuelve en
``SAY::``), sin tocar agent.py. Con parámetro:

    @tool(descripcion="Busca en Spotify", frases=["pon {consulta} en spotify"])
    def spotify(consulta):
        ...

``consulta`` llega como argumento tanto desde la frase-atajo como si el LLM
elige el tool por su cuenta. Si la función declara un parámetro ``context``,
recibe la instancia del agente.
"""
import inspect
import re
import traceback

from core import fallos
from tools.registry import register_tool

# Resultados con formato especial que agent.py ya sabe manejar: no se envuelven.
_PASSTHROUGH_EXACT = {"INVALID_ACTION", "SEARCH_EMPTY", "SEARCH_ERROR",
                       "SILENCIO"}
_PASSTHROUGH_PREFIX_RE = re.compile(r"^[A-Z][A-Z_]*::")

_TYPE_MAP = {int: "integer", float: "number", bool: "boolean", str: "string"}


def _json_type(annotation):
    return _TYPE_MAP.get(annotation, "string")


def _coerce(value, annotation):
    """Los atajos capturan texto; convierte a int/float si la función lo pide."""
    try:
        if annotation is int:
            return int(float(str(value).strip().replace(",", ".")))
        if annotation is float:
            return float(str(value).strip().replace(",", "."))
        if annotation is bool:
            return str(value).strip().lower() in ("1", "true", "si", "sí", "yes")
    except (TypeError, ValueError):
        return value
    return value


def _wrap_result(result):
    if result is None:
        return "SAY::Listo."
    result = str(result)
    if result in _PASSTHROUGH_EXACT or _PASSTHROUGH_PREFIX_RE.match(result):
        return result
    return "SAY::" + result


def build_schema(name, descripcion, params, frases=None):
    """Arma el schema de Ollama a partir de la descripción y los parámetros.

    params: {nombre: {"type": ..., "description": ..., "required": bool}}
    """
    description = descripcion.strip()
    if frases:
        # Un par de ejemplos concretos ayuda a los modelos pequeños a elegir bien.
        examples = [f for f in frases if "{" not in f][:3] or frases[:3]
        description += " Use when the user says things like: " + "; ".join(f'"{e}"' for e in examples) + "."

    properties = {}
    required = []
    for pname, spec in params.items():
        properties[pname] = {"type": spec["type"], "description": spec["description"]}
        if spec["required"]:
            required.append(pname)

    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


def tool(descripcion, frases=None, parametros=None, nombre=None, aliases=None, config_flag=None,
         patrones=None):
    """Registra la función decorada como tool de BMO.

    descripcion: qué hace (lo lee el LLM; inglés o español).
    frases: frases-atajo; los {huecos} se pasan como argumentos.
    parametros: {"consulta": "Qué buscar"} para describir parámetros (opcional;
        los nombres y tipos salen de la firma de la función).
    nombre: nombre del tool (por defecto, el de la función).
    aliases: nombres alternativos que el LLM podría inventar.
    config_flag: llave de config.json que activa/desactiva el atajo.
    patrones: regex crudos (avanzado), p. ej. anclados con ^...$ para órdenes que deben ser la
        frase completa. Los grupos con nombre pasan como argumentos.
    """
    def decorator(func):
        tool_name = nombre or func.__name__
        sig = inspect.signature(func)
        wants_context = "context" in sig.parameters
        descriptions = parametros or {}

        params = {}
        annotations = {}
        for pname, p in sig.parameters.items():
            if pname == "context" or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                continue
            annotation = p.annotation if p.annotation is not inspect.Parameter.empty else str
            annotations[pname] = annotation
            params[pname] = {
                "type": _json_type(annotation),
                "description": descriptions.get(pname, pname.replace("_", " ")),
                "required": p.default is inspect.Parameter.empty,
            }

        # Los {huecos} de las frases deben existir como parámetros de la función.
        for frase in (frases or []):
            for hueco in re.findall(r"\{(\w+)\}", frase):
                if hueco not in params:
                    raise ValueError(
                        f"@tool '{tool_name}': la frase {frase!r} usa {{{hueco}}} "
                        f"pero la función no tiene un parámetro '{hueco}'."
                    )

        def handler(args=None, context=None):
            args = dict(args or {})
            # Algunos modelos mandan {"value": ...} o {"query": ...} para tools de un solo parámetro.
            if len(params) == 1:
                only = next(iter(params))
                if only not in args:
                    for alt in ("value", "query", "text", "input"):
                        if alt in args:
                            args[only] = args.pop(alt)
                            break
            kwargs = {k: _coerce(v, annotations[k]) for k, v in args.items() if k in params}
            missing = [k for k, spec in params.items() if spec["required"] and k not in kwargs]
            if missing:
                return "SAY::Me faltó saber " + ", ".join(missing) + "."
            if wants_context:
                kwargs["context"] = context
            try:
                return _wrap_result(func(**kwargs))
            except Exception as e:
                print(f"[TOOLS] Error en '{tool_name}': {e}", flush=True)
                fallos.registrar_seguro(f"tool.{tool_name}", e)
                traceback.print_exc()
                return "SAY::Algo falló al hacer eso."

        schema = build_schema(tool_name, descripcion, params, frases)
        register_tool(tool_name, schema, handler, aliases=aliases, phrases=frases, patterns=patrones,
                      config_flag=config_flag)
        func.tool_name = tool_name
        return func

    return decorator
