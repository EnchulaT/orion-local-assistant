"""Lo que el LLM recibe en cada turno: tools activos, few-shots y system prompt.

`preparar_llm(config)` carga los tools del usuario (tools/mis_tools + tools.yaml, si
"generic_tools_enabled") y arma el system prompt con la lista real de tools, las reglas para voz y
los extras de config (más la memoria larga). Lo usan el agente al arrancar y los benchmarks.
"""
import os
import re
from collections import namedtuple

import tools
from llm.prompts import (BASE_SYSTEM_PROMPT, BASE_SYSTEM_PROMPT_COMPACTO, TOOL_FEW_SHOT,
                         TOOL_FEW_SHOT_COMPACTO, compactar_tools)

ContextoLLM = namedtuple("ContextoLLM", "tools few_shot system_prompt")

REGLAS_HABLADAS = (
    "SPOKEN QUALITY RULES:\n"
    "- Always reply in the SAME language the user used (Spanish by default when spoken in Spanish).\n"
    "- Output plain spoken text only: NO markdown (**bold**, *italics*, # headings, bullet lists), NO emojis, NO raw URLs.\n"
    "- When the user is just chatting, answer in 2-4 natural spoken sentences: say something concrete and "
    "add a small comment or opinion of your own, like a friend would. Quick factual answers can be shorter.\n"
    "- Do NOT end your answers with a question. Ask something only when you truly need information to help. "
    "Never close with offers like '¿Qué necesitas hacer hoy?', '¿En qué más te ayudo?' or '¿Qué piensas?'.\n"
    "- For search_web queries in Spanish or about local topics, write the query in Spanish."
)
_LISTA_TOOLS = re.compile(
    r"- Your only real tools are:.*?Never say you have no tools, and never invent tools you don't have\.",
    re.DOTALL)


def build_system_prompt(tools_list, extras="", base=BASE_SYSTEM_PROMPT):
    """El prompt base con la lista real de tools activos, las reglas para voz y los extras."""
    nombres = [t["function"]["name"] for t in (tools_list or []) if t.get("function", {}).get("name")]
    prompt = base
    if nombres:
        prompt = _LISTA_TOOLS.sub(
            lambda m: ("- Your only real tools are: " + ", ".join(nombres)
                       + ".\n  If asked what tools/abilities you have, list these in plain spoken text.\n"
                       "  Never say you have no tools, and never invent tools you don't have."),
            prompt)
    partes = [prompt.strip(), REGLAS_HABLADAS]
    if extras and extras.strip():
        partes.append(extras.strip())
    return "\n\n".join(partes)


def preparar_llm(config, entorno=os.environ):
    if config.get("generic_tools_enabled", True):
        tools.load_user_tools(config)
    lista = tools.get_tools()
    # Variante compacta (menos tokens); la variable de entorno permite medirla sin tocar config.json.
    compacto = bool(config.get("prompt_compacto")) or entorno.get("BMO_PROMPT_COMPACTO") == "1"
    base, few_shot = BASE_SYSTEM_PROMPT, TOOL_FEW_SHOT
    if compacto:
        base, few_shot, lista = BASE_SYSTEM_PROMPT_COMPACTO, TOOL_FEW_SHOT_COMPACTO, compactar_tools(lista)
    extras = config.get("system_prompt_extras") or ""
    if config.get("memoria_larga"):
        from core import memoria_larga
        extras = f"{extras}\n{memoria_larga.para_prompt()}"
    return ContextoLLM(lista, few_shot, build_system_prompt(lista, extras, base))
