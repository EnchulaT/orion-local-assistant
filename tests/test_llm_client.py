import llm.client as client


def test_keep_alive_sale_de_options(monkeypatch):
    vistos = []
    monkeypatch.setattr(client.ollama, "chat", lambda **kw: vistos.append(kw) or "ok")
    opciones = {"keep_alive": "-1", "temperature": 0.3}
    assert client.ollama_chat_safe(model="granite4.1:3b", messages=[], options=opciones) == "ok"
    kw = vistos[0]
    assert kw["keep_alive"] == -1                      # argumento de verdad, no opción ignorada
    assert "keep_alive" not in kw["options"] and kw["options"]["temperature"] == 0.3
    assert opciones["keep_alive"] == "-1"              # no muta el dict compartido del agente


def test_keep_alive_explicito_manda(monkeypatch):
    vistos = []
    monkeypatch.setattr(client.ollama, "chat", lambda **kw: vistos.append(kw))
    client.ollama_chat_safe(model="x", messages=[], keep_alive="10m", options={"keep_alive": "-1"})
    assert vistos[0]["keep_alive"] == "10m"



def test_think_false_en_razonadores_y_nada_en_los_demas(monkeypatch):
    vistos = []
    monkeypatch.setattr(client.ollama, "chat", lambda **kw: vistos.append(kw))
    client.ollama_chat_safe(model="granite4.1:3b", messages=[])
    client.ollama_chat_safe(model="llama3.2:3b", messages=[])
    assert vistos[0]["think"] is False
    assert "think" not in vistos[1]


def test_think_rechazado_se_repite_sin_el_y_se_recuerda(monkeypatch):
    vistos = []

    def chat(**kw):
        vistos.append(kw)
        if "think" in kw:
            raise client.ollama.ResponseError("model does not support think")
        return "ok"

    monkeypatch.setattr(client.ollama, "chat", chat)
    monkeypatch.setattr(client, "_SIN_THINK", set())
    assert client.ollama_chat_safe(model="qwen3:1.7b", messages=[]) == "ok"
    assert client.ollama_chat_safe(model="qwen3:1.7b", messages=[]) == "ok"
    assert [("think" in kw) for kw in vistos] == [True, False, False]   # la 2.ª llamada ya no lo intenta


def test_otro_response_error_no_se_traga(monkeypatch):
    import pytest

    def chat(**kw):
        raise client.ollama.ResponseError("model not found")

    monkeypatch.setattr(client.ollama, "chat", chat)
    with pytest.raises(client.ollama.ResponseError):
        client.ollama_chat_safe(model="gemma4:e2b", messages=[])
