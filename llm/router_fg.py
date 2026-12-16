"""Router de tools afinado (FunctionGemma 270M, router_bmo/): ¿qué tool pide la frase y con qué argumentos?

Corre en un llama-server propio (otro puerto) con el GGUF que deja el cuaderno de Kaggle
(`models/llm/router-bmo-q8_0.gguf`). El prompt es el mismo del entrenamiento: el «developer» con la
lista de nombres de tools (`metricas.json` → "sistema") y la frase; responde
`<start_function_call>call:set_timer{seconds:300}<end_function_call>` o `sin_tool`.
Se usa tras los atajos cuando router_tools está habilitado.
"""
import json
import re
import time
from pathlib import Path


_LLAMADA = re.compile(r"call:(\w+)\{(.*?)\}(?:<end_function_call>|$)", re.S)
_ARG = re.compile(r"(\w+):(<escape>.*?<escape>|[^,}]*)")


def prompt(sistema, texto):
    """El prompt de la plantilla de FunctionGemma sin el <bos> (lo pone llama-server)."""
    return (f"<start_of_turn>developer\n{sistema}<end_of_turn>\n"
            f"<start_of_turn>user\n{texto}<end_of_turn>\n<start_of_turn>model\n")


def leer_salida(texto):
    """(tool | None, args) de la respuesta del router."""
    m = _LLAMADA.search(texto or "")
    if not m:
        return None, {}
    args = {}
    for clave, valor in _ARG.findall(m.group(2)):
        valor = valor.replace("<escape>", "").strip()
        args[clave] = int(valor) if re.fullmatch(r"-?\d+", valor) else valor
    return m.group(1), args


class RouterFG:
    def __init__(self, config, gguf, metricas):
        from llm import llamacpp
        datos = json.loads(Path(metricas).read_text(encoding="utf-8"))
        self.sistema = datos["sistema"]
        cfg = {**config, "llamacpp_modelo": str(gguf), "llamacpp_puerto": int(config["llamacpp_puerto"]) + 2,
               "llamacpp_ctx": 1024, "llamacpp_cache_ram_mb": 0,
               "llamacpp_hilos": config["router_hilos"]}     # 270M: con pocos hilos sobra
        self.servidor = llamacpp.Servidor(cfg)

    def elegir(self, texto):
        """(tool | None, args, segundos)."""
        self.servidor.arrancar()
        t0 = time.perf_counter()
        r = self.servidor.http.post(f"{self.servidor.url}/completion", timeout=60, allow_redirects=False, json={
            "prompt": prompt(self.sistema, texto), "n_predict": 48, "temperature": 0, "cache_prompt": True,
            "stop": ["<end_function_call>", "<end_of_turn>"]})
        r.raise_for_status()
        contenido = r.json().get("content", "")
        if "call:" in contenido and not contenido.rstrip().endswith("}"):
            contenido += "}"
        tool, args = leer_salida(contenido)
        return tool, args, time.perf_counter() - t0

    def detener(self):
        self.servidor.detener()


_TEXTO_ENTERO = {"crear_recordatorio", "listar_recordatorios", "completar_recordatorio"}


def _palabras(texto):
    from core.numeros_habla import plegar
    return set(re.findall(r"[a-z0-9ñ]+", plegar(texto)))


def corregir_args(tool, args, texto):
    """Los argumentos del router, corregidos con reglas: el router acierta la tool pero se equivoca
    en números («diez minutos» → 900) y a veces cambia nombres («Baltazar» → «Bartholomew»).
      - números (temporizador, volumen): de core.numeros_habla, sobre lo que dijo el usuario;
      - textos libres: se queda el del router solo si todas sus palabras están en la frase; si no,
        la frase limpia (tools.web_search.limpiar_consulta);
      - recordatorios: la frase entera (sus handlers entienden la fecha ahí)."""
    from core.numeros_habla import duracion_segundos, numero
    from tools.web_search import limpiar_consulta
    args = dict(args or {})
    dichas = _palabras(texto)
    if tool == "set_timer":
        s = duracion_segundos(texto)
        if s:
            args["seconds"] = s
    elif tool == "tv_fijar_volumen":
        n = numero(texto)
        if n is not None:
            args["nivel"] = n
    elif tool in ("tv_subir_volumen", "tv_bajar_volumen"):
        n = numero(texto)
        if n is not None:
            args["cantidad"] = n
        else:
            args.pop("cantidad", None)
    elif tool in _TEXTO_ENTERO:
        args["texto"] = texto
    if tool == "clima":
        args["texto"] = texto
    for clave, valor in list(args.items()):
        if clave == "texto" or not isinstance(valor, str):
            continue
        if not _palabras(valor) <= dichas:
            if clave in ("query",):
                args[clave] = limpiar_consulta(texto)
            else:
                args.pop(clave)
    return args
