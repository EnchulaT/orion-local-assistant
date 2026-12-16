"""llm/llamacpp.py: las partes puras (sin arrancar llama-server)."""
import json

import pytest

from llm import llamacpp


def _manifiesto(raiz, nombre, tag, digest):
    ruta = raiz / "manifests" / "registry.ollama.ai" / "library" / nombre / tag
    ruta.parent.mkdir(parents=True)
    ruta.write_text(json.dumps({"layers": [
        {"mediaType": "application/vnd.ollama.image.template", "digest": "sha256:aaa"},
        {"mediaType": "application/vnd.ollama.image.model", "digest": f"sha256:{digest}"},
    ]}))
    blob = raiz / "blobs" / f"sha256-{digest}"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(b"GGUF")
    return blob


def test_resolver_gguf_usa_el_blob_de_ollama(tmp_path):
    blob = _manifiesto(tmp_path, "granite4.1", "3b", "abc123")
    assert llamacpp.resolver_gguf("granite4.1:3b", tmp_path) == str(blob)


def test_resolver_gguf_sin_tag_es_latest(tmp_path):
    blob = _manifiesto(tmp_path, "lfm2", "latest", "def456")
    assert llamacpp.resolver_gguf("lfm2", tmp_path) == str(blob)


def test_resolver_gguf_acepta_una_ruta_directa(tmp_path):
    archivo = tmp_path / "modelo.gguf"
    archivo.write_bytes(b"GGUF")
    assert llamacpp.resolver_gguf(str(archivo), tmp_path) == str(archivo)


def test_resolver_gguf_sin_modelo_falla_claro(tmp_path):
    with pytest.raises(FileNotFoundError, match="granite"):
        llamacpp.resolver_gguf("granite9:1b", tmp_path)


def test_a_openai_da_ids_a_los_tool_calls_y_textos_a_los_argumentos():
    msgs = [
        {"role": "user", "content": "¿Qué hora es?"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "get_time", "arguments": {"zona": "Bogotá"}}}]},
        {"role": "tool", "content": "Son las 9."},
    ]
    out = llamacpp.a_openai(msgs)
    call = out[1]["tool_calls"][0]
    assert call["type"] == "function" and call["id"]
    assert json.loads(call["function"]["arguments"]) == {"zona": "Bogotá"}
    assert out[2]["tool_call_id"] == call["id"]
    assert msgs[1]["tool_calls"][0]["function"]["arguments"] == {"zona": "Bogotá"}  # no muta


def test_opciones_openai_traduce_las_de_ollama():
    o = llamacpp.opciones_openai({"temperature": 0.3, "num_predict": 220, "top_k": 40, "top_p": 0.9,
                                  "num_thread": 12, "keep_alive": "-1"})
    assert o == {"temperature": 0.3, "max_tokens": 220, "top_k": 40, "top_p": 0.9}


def _sse(*deltas, timings=None, fin="stop"):
    trozos = [{"choices": [{"delta": d, "finish_reason": None}]} for d in deltas]
    trozos.append({"choices": [{"delta": {}, "finish_reason": fin}],
                   **({"timings": timings} if timings else {})})
    return trozos


def test_traducir_stream_de_texto():
    chunks = list(llamacpp.traducir_stream(_sse({"content": "Hola"}, {"content": " BMO"},
                                                timings={"prompt_n": 9, "prompt_ms": 50.0,
                                                         "predicted_n": 2, "predicted_ms": 200.0})))
    assert "".join(c["message"].get("content", "") for c in chunks) == "Hola BMO"
    final = chunks[-1]
    assert final["done"] and final["prompt_eval_count"] == 9 and final["eval_count"] == 2
    assert final["eval_duration"] == 200_000_000


def test_traducir_stream_junta_los_tool_calls_por_trozos():
    chunks = list(llamacpp.traducir_stream(_sse(
        {"tool_calls": [{"index": 0, "function": {"name": "set_timer", "arguments": "{\"min"}}]},
        {"tool_calls": [{"index": 0, "function": {"arguments": "utos\": 5}"}}]},
        fin="tool_calls")))
    calls = [tc for c in chunks for tc in (c["message"].get("tool_calls") or [])]
    assert calls == [{"function": {"name": "set_timer", "arguments": {"minutos": 5}}}]


def test_traducir_stream_marca_el_corte_por_largo():
    chunks = list(llamacpp.traducir_stream(_sse({"content": "bla"}, fin="length")))
    assert chunks[-1]["done_reason"] == "length"


def test_respuesta_completa_como_ollama():
    r = llamacpp.respuesta_completa({"choices": [{"message": {"content": "Listo", "tool_calls": [
        {"id": "x", "type": "function", "function": {"name": "get_time", "arguments": "{}"}}]},
        "finish_reason": "tool_calls"}]})
    assert r["message"]["content"] == "Listo"
    assert r["message"]["tool_calls"] == [{"function": {"name": "get_time", "arguments": {}}}]
    assert r["done"]


def test_clave_cache_cambia_con_el_prompt_y_no_con_el_orden_de_claves():
    base = dict(modelo="/m.gguf", ctx=8192, mensajes=[{"role": "system", "content": "a"}], tools=[])
    k1 = llamacpp.clave_cache(**base)
    assert k1 == llamacpp.clave_cache(**{**base, "mensajes": [{"content": "a", "role": "system"}]})
    assert k1 != llamacpp.clave_cache(**{**base, "mensajes": [{"role": "system", "content": "b"}]})
    assert k1 != llamacpp.clave_cache(**{**base, "ctx": 4096})


def test_limpiar_cache_deja_las_mas_nuevas(tmp_path):
    import os
    for i, n in enumerate(["bmo-a.bin", "bmo-b.bin", "bmo-c.bin"]):
        p = tmp_path / n
        p.write_bytes(b"x")
        os.utime(p, (i, i))
    (tmp_path / "otro.txt").write_text("no tocar")
    llamacpp.limpiar_cache(tmp_path, conservar=2)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bmo-b.bin", "bmo-c.bin", "otro.txt"]


def test_usa_llamacpp_solo_para_el_modelo_de_texto_sin_imagenes():
    cfg = {"llm_backend": "llamacpp", "text_model": "granite4.1:3b"}
    assert llamacpp.le_toca(cfg, "granite4.1:3b", [{"role": "user", "content": "hola"}])
    assert not llamacpp.le_toca(cfg, "gemma4:e2b", [{"role": "user", "content": "hola"}])
    assert not llamacpp.le_toca(cfg, "granite4.1:3b", [{"role": "user", "content": "x", "images": ["a.jpg"]}])
    assert not llamacpp.le_toca({**cfg, "llm_backend": "ollama"}, "granite4.1:3b", [])


def test_charla_va_a_su_propio_servidor():
    from llm import llamacpp
    cfg = {"llm_backend": "llamacpp", "charla_modelo": "models/llm/aya.gguf", "llamacpp_puerto": 8190}
    assert llamacpp.es_charla(cfg, "models/llm/aya.gguf")
    assert not llamacpp.es_charla(cfg, "bonsai")
    assert not llamacpp.es_charla({**cfg, "llm_backend": "ollama"}, "models/llm/aya.gguf")
    assert not llamacpp.es_charla({**cfg, "charla_modelo": ""}, "")
