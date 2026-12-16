"""Wrapper sobre ollama.chat() con override de `think=` por modelo."""
import ollama

# --- MODEL-SPECIFIC "THINKING" OVERRIDE ---
# benchmark_models.py detectó que algunos modelos de Ollama (familia qwen3,
# granite3.1-moe, etc.) traen "thinking" activado por defecto y, si no se
# fuerza think=False explícitamente, la latencia se dispara (se llegó a
# medir hasta 68s en un solo turno). Esa lógica (get_model_config) vivía
# SOLO en el harness de benchmark y nunca se portó al agente real: ninguna
# de las llamadas a ollama.chat() de más abajo pasaba `think=`. Si algún
# día cambias text_model en config.json a un modelo de una de estas
# familias, este bloque es lo que evita repetir el mismo blowup en
# producción. Agrega el substring aquí si detectas el mismo síntoma
# (primer token muy lento, sin contenido de razonamiento visible) en un
# modelo nuevo.
THINKING_MODEL_HINTS = ("qwen3", "granite3.1-moe", "granite4", "gemma4", "deepseek-r1", "gpt-oss")
# Modelos que rechazaron `think` (cliente viejo o modelo sin esa opción): no se vuelve a mandar.
_SIN_THINK = set()
# Config del backend (llm_backend...). Vacía = todo va a Ollama, como siempre.
_CONFIG = {}


def configurar(config):
    """Guarda la config para decidir el backend: con "llm_backend": "llamacpp" el modelo de texto
    va a llama-server (llm/llamacpp.py) y lo demás (visión) sigue en Ollama."""
    _CONFIG.clear()
    _CONFIG.update(config)


def get_think_override(model_name):
    """None = no tocar `think` (dejar que el modelo/servidor decida).
    False = forzar think=False porque este modelo lo necesita."""
    lower = (model_name or "").lower()
    if any(hint in lower for hint in THINKING_MODEL_HINTS):
        return False
    return None


def preparar_kwargs(kwargs):
    """Saca `keep_alive` de `options` y lo pasa como argumento de ollama.chat().

    Ollama solo respeta keep_alive como parámetro de la petición; dentro de options
    se ignora, así que el modelo se descargaba a los 5 min (por defecto) y el turno
    siguiente recargaba y re-procesaba el system prompt entero (~3300 tokens: medidos
    88 s en CPU en frío). Un keep_alive explícito en kwargs manda sobre el de options.
    No muta el dict de opciones (es compartido entre llamadas en agent.py)."""
    opciones = kwargs.get("options")
    if not isinstance(opciones, dict) or "keep_alive" not in opciones:
        return kwargs
    kwargs = dict(kwargs)
    opciones = dict(opciones)
    valor = opciones.pop("keep_alive")
    kwargs["options"] = opciones
    if "keep_alive" not in kwargs:
        try:
            kwargs["keep_alive"] = int(valor)       # "-1" -> -1 (para siempre)
        except (TypeError, ValueError):
            kwargs["keep_alive"] = valor            # "10m", "1h"...
    return kwargs


def ollama_chat_safe(**kwargs):
    """ollama.chat() con keep_alive bien pasado (preparar_kwargs) y `think=False` en los modelos
    razonadores (THINKING_MODEL_HINTS). Si el cliente o el modelo no aceptan `think` (TypeError o
    un ResponseError que lo menciona), se repite sin él y se recuerda para ese modelo."""
    kwargs = preparar_kwargs(kwargs)
    modelo = kwargs.get("model", "")
    from llm import llamacpp
    if llamacpp.es_resumen(_CONFIG, modelo):
        return llamacpp.servidor_resumen(_CONFIG).chat(**kwargs)
    if llamacpp.es_charla(_CONFIG, modelo):
        return llamacpp.servidor_charla(_CONFIG).chat(**kwargs)
    if llamacpp.le_toca(_CONFIG, modelo, kwargs.get("messages")):
        return llamacpp.servidor(_CONFIG).chat(**kwargs)
    think = get_think_override(modelo)
    if think is None or modelo in _SIN_THINK:
        return ollama.chat(**kwargs)
    try:
        return ollama.chat(**kwargs, think=think)
    except TypeError:
        _SIN_THINK.add(modelo)
        return ollama.chat(**kwargs)
    except ollama.ResponseError as e:
        if "think" not in str(e).lower():
            raise
        _SIN_THINK.add(modelo)
        return ollama.chat(**kwargs)
