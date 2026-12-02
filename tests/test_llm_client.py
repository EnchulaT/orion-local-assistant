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

