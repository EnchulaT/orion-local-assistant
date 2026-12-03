from llm.prompts import BASE_SYSTEM_PROMPT_COMPACTO, TOOL_FEW_SHOT, TOOL_FEW_SHOT_COMPACTO, compactar_tools

TOOL = {"type": "function", "function": {
    "name": "calculate", "description": "Evalúa una expresión. Soporta + - *. No la calcules tú.",
    "parameters": {"type": "object", "required": ["expression"], "properties": {
        "expression": {"type": "string", "description": "Expresión, p. ej. '542*3'."}}}}}


def test_compactar_tools_no_toca_el_original_y_conserva_la_forma():
    compacto = compactar_tools([TOOL])[0]["function"]
    assert compacto["description"] == "Evalúa una expresión."
    assert compacto["parameters"]["properties"] == {"expression": {"type": "string"}}
    assert compacto["parameters"]["required"] == ["expression"]
    assert "description" in TOOL["function"]["parameters"]["properties"]["expression"]


def test_few_shots_compactos_siguen_cerrando_cada_llamada():
    assert len(TOOL_FEW_SHOT_COMPACTO) == len(TOOL_FEW_SHOT) - 3
    for i, m in enumerate(TOOL_FEW_SHOT_COMPACTO):
        if m.get("tool_calls"):
            assert TOOL_FEW_SHOT_COMPACTO[i + 1]["role"] == "tool"


def test_el_prompt_compacto_conserva_la_linea_que_se_reescribe():
    assert "- Your only real tools are:" in BASE_SYSTEM_PROMPT_COMPACTO
    assert "never invent tools you don't have." in BASE_SYSTEM_PROMPT_COMPACTO
