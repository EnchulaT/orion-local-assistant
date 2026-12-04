"""Módulo de herramientas (tools) para be-more-agent.

Para añadir un tool NO hace falta editar este archivo ni agent.py:
  - con Python: suelta un .py en tools/mis_tools/ usando el decorador @tool
  - sin Python: añade una entrada a tools.yaml (abrir URL / lanzar comando)
Ver README ("Cómo añadir un tool").
"""
from tools.registry import (
    register_tool, get_tools, get_aliases, get_shortcuts, match_shortcut, match_varios, execute_tool,
    tiene_evidencia, nombre_canonico, leer_llamada,
)
from tools.decorator import tool
from tools.loader import load_user_tools

# Importar submódulos para que sus decoradores/llamadas a register_tool se ejecuten
import tools.system_tools
import tools.web_search
import tools.vision
import tools.ventana_bmo
import tools.chistes
import tools.recordatorios
import tools.apps
import tools.charla
import tools.telephony  # noqa: F401 (estos imports solo registran sus tools)

__all__ = [
    "register_tool",
    "tool",
    "load_user_tools",
    "get_tools",
    "get_aliases",
    "get_shortcuts",
    "match_shortcut",
    "execute_tool",
    "nombre_canonico",
    "leer_llamada",
    "tiene_evidencia",
]
