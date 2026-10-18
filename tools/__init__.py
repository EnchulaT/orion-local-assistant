"""Módulo de herramientas (tools) para be-more-agent."""
from tools.registry import register_tool, get_tools, get_aliases, execute_tool

# Importar submódulos para que sus decoradores/llamadas a register_tool se ejecuten
import tools.system_tools
import tools.web_search
import tools.vision
import tools.telephony

__all__ = [
    "register_tool",
    "get_tools",
    "get_aliases",
    "execute_tool",
]
