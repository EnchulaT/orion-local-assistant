"""Registro y despachador de herramientas para el agente."""

_SCHEMAS = []
_HANDLERS = {}
_ALIASES = {}


def register_tool(name, schema, handler=None, aliases=None):
    """Registra una herramienta con su schema de Ollama, función de ejecución y alias opcionales."""
    _SCHEMAS.append(schema)
    if handler:
        _HANDLERS[name] = handler
    if aliases:
        for alias in aliases:
            _ALIASES[alias.lower().strip()] = name


def get_tools():
    """Devuelve la lista de schemas de todas las herramientas registradas (compatible con Ollama)."""
    return list(_SCHEMAS)


def get_aliases():
    """Devuelve el diccionario de alias."""
    return dict(_ALIASES)


def execute_tool(tool_name, args=None, context=None):
    """Despacha una llamada a herramienta por nombre o alias.
    
    tool_name: nombre de la función (ej. 'search_web' o alias 'google').
    args: dict de argumentos ya parseados (ej. {'query': '...'}).
    context: contexto opcional (ej. referencia a la instancia del agente / GUI).
    """
    args = args or {}
    raw_action = (tool_name or "").lower().strip()
    canonical_name = _ALIASES.get(raw_action, raw_action)

    print(f"ACTION: {raw_action} -> {canonical_name}", flush=True)

    handler = _HANDLERS.get(canonical_name)
    if not handler:
        return "INVALID_ACTION"

    return handler(args, context=context)
