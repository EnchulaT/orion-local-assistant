"""El modelo de texto servido por llama-server, con la caché del prompt guardada en disco.

Con `"llm_backend": "llamacpp"` las llamadas al modelo de texto (`text_model`) van a un llama-server
propio en vez de a Ollama (la visión sigue en Ollama). La ventaja es la caché: el prefill del prompt
fijo (system + few-shots + tools, ~3500 tokens) tarda 26-30 s en frío; llama-server puede guardar
ese estado en un archivo (`/slots/0?action=save`, ~300 MB) y restaurarlo en el siguiente arranque en
~0,1 s. Medido en `benchmarks/results/llm_cache_disco.md`.

El GGUF es el mismo blob que ya bajó Ollama (no se duplica en disco): `resolver_gguf("granite4.1:3b")`.
Las respuestas se devuelven con la forma de `ollama.chat` (dicts con `message`, `done`...), así
`stream_hablado`, `tools.leer_llamada` y el resto no notan la diferencia.
"""
import hashlib
import json
import os
import secrets
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

import requests

from core.registro_sesion import registrar

_RAIZ_OLLAMA = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
_OPCIONES = {"temperature": "temperature", "num_predict": "max_tokens", "top_k": "top_k",
             "top_p": "top_p", "seed": "seed", "repeat_penalty": "repeat_penalty"}


# --- Partes puras -------------------------------------------------------------------------------

def resolver_gguf(modelo, raiz=_RAIZ_OLLAMA):
    """Ruta del GGUF: el propio `modelo` si es un archivo, si no el blob del modelo de Ollama."""
    if os.path.isfile(modelo):
        return modelo
    nombre, _, tag = modelo.partition(":")
    partes = nombre.split("/") if "/" in nombre else ["library", nombre]
    manifiesto = Path(raiz, "manifests", "registry.ollama.ai", *partes, tag or "latest")
    try:
        capas = json.loads(manifiesto.read_text())["layers"]
        digest = next(c["digest"] for c in capas if c["mediaType"].endswith(".model"))
    except (OSError, ValueError, KeyError, StopIteration):
        raise FileNotFoundError(f"No encuentro el GGUF de '{modelo}' (ni archivo ni modelo de Ollama "
                                f"en {raiz}). Bájalo con: ollama pull {modelo}") from None
    blob = Path(raiz, "blobs", digest.replace(":", "-"))
    if not blob.is_file():
        raise FileNotFoundError(f"Falta el blob de '{modelo}': {blob}")
    return str(blob)


def a_openai(mensajes):
    """Mensajes de Ollama → OpenAI: los tool calls llevan id y argumentos en texto JSON, y cada
    respuesta de tool apunta al último id. No muta la entrada."""
    out, n = [], 0
    for m in mensajes:
        m = {k: v for k, v in m.items() if k != "images"}
        if m.get("tool_calls"):
            calls = []
            for tc in m["tool_calls"]:
                n += 1
                fn = tc.get("function") or {}
                args = fn.get("arguments") or {}
                calls.append({"id": f"call_{n}", "type": "function",
                              "function": {"name": fn.get("name", ""),
                                           "arguments": args if isinstance(args, str)
                                           else json.dumps(args, ensure_ascii=False)}})
            m["tool_calls"] = calls
        if m.get("role") == "tool":
            m["tool_call_id"] = f"call_{n}"
        out.append(m)
    return out


def opciones_openai(opciones):
    """Las opciones de Ollama que tienen equivalente (num_thread, keep_alive... no aplican)."""
    return {_OPCIONES[k]: v for k, v in (opciones or {}).items() if k in _OPCIONES}


def _argumentos(texto):
    if isinstance(texto, dict):
        return texto
    try:
        args = json.loads(texto or "{}")
    except ValueError:
        return texto or {}
    return args if isinstance(args, dict) else {}


def _estadisticas(timings):
    t = timings or {}
    return {"prompt_eval_count": t.get("prompt_n", 0),
            "prompt_eval_duration": int(t.get("prompt_ms", 0) * 1e6),
            "eval_count": t.get("predicted_n", 0),
            "eval_duration": int(t.get("predicted_ms", 0) * 1e6)}


def traducir_stream(eventos):
    """Eventos SSE ya decodificados de /v1/chat/completions → chunks con forma de ollama.chat.
    Los tool calls llegan en trozos (argumentos partidos): se juntan y salen enteros al final."""
    llamadas = {}
    fin, timings = None, {}
    for ev in eventos:
        timings = ev.get("timings") or timings
        eleccion = (ev.get("choices") or [{}])[0]
        fin = eleccion.get("finish_reason") or fin
        delta = eleccion.get("delta") or {}
        for tc in delta.get("tool_calls") or []:
            actual = llamadas.setdefault(tc.get("index", 0), {"name": "", "arguments": ""})
            fn = tc.get("function") or {}
            actual["name"] += fn.get("name") or ""
            actual["arguments"] += fn.get("arguments") or ""
        if delta.get("content"):
            yield {"message": {"role": "assistant", "content": delta["content"]}, "done": False}
    if llamadas:
        yield {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": c["name"], "arguments": _argumentos(c["arguments"])}}
            for _, c in sorted(llamadas.items())]}, "done": False}
    yield {"message": {"role": "assistant", "content": ""}, "done": True,
           "done_reason": "length" if fin == "length" else "stop", **_estadisticas(timings)}


def respuesta_completa(datos):
    """Respuesta sin streaming de /v1/chat/completions → forma de ollama.chat."""
    eleccion = (datos.get("choices") or [{}])[0]
    msg = eleccion.get("message") or {}
    salida = {"role": "assistant", "content": msg.get("content") or ""}
    if msg.get("tool_calls"):
        salida["tool_calls"] = [{"function": {"name": (tc.get("function") or {}).get("name", ""),
                                              "arguments": _argumentos((tc.get("function") or {}).get("arguments"))}}
                                for tc in msg["tool_calls"]]
    return {"message": salida, "done": True,
            "done_reason": "length" if eleccion.get("finish_reason") == "length" else "stop",
            **_estadisticas(datos.get("timings"))}


def clave_cache(modelo, ctx, mensajes, tools):
    """Huella del estado guardado: cambia si cambia el modelo (ruta y tamaño), el contexto o el
    prompt fijo. Restaurar un estado de otro prompt daría respuestas sin sentido."""
    tam = os.path.getsize(modelo) if os.path.isfile(modelo) else 0
    texto = json.dumps([modelo, tam, ctx, mensajes, tools], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


def limpiar_cache(carpeta, conservar=2):
    """Borra los estados viejos (`bmo-*.bin`), dejando los `conservar` más nuevos."""
    archivos = sorted(Path(carpeta).glob("bmo-*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    for viejo in archivos[conservar:]:
        viejo.unlink(missing_ok=True)


def le_toca(config, modelo, mensajes):
    """¿Esta llamada va a llama-server? Solo el modelo de texto y sin imágenes."""
    return (config.get("llm_backend") == "llamacpp" and modelo == config.get("text_model")
            and not any(m.get("images") for m in mensajes or []))


# --- El servidor --------------------------------------------------------------------------------

class Servidor:
    """Un llama-server propio con un solo slot y la caché en disco."""

    def __init__(self, config):
        self.config = config
        self.modelo = resolver_gguf(config["llamacpp_modelo"] or config["text_model"])
        self.puerto = int(config["llamacpp_puerto"])
        self.url = f"http://127.0.0.1:{self.puerto}"
        self.carpeta = Path(config["llamacpp_cache_dir"]).resolve()
        self.proceso = None
        self._candado = threading.Lock()
        self._clave = secrets.token_urlsafe(32)
        self.http = requests.Session()
        self.http.trust_env = False  # El prompt se queda en loopback aun si hay un proxy configurado.
        self.http.headers["Authorization"] = "Bearer " + self._clave

    def comando(self):
        from llm.opciones import OLLAMA_NUM_THREAD
        c = self.config
        prefijo = ["nice", "-n", "10"] if c.get("baja_prioridad") else []
        return prefijo + [c["llamacpp_server"], "-m", self.modelo, "--host", "127.0.0.1", "--port", str(self.puerto),
                "-c", str(c["llamacpp_ctx"]), "-np", "1", "--jinja", "--no-webui",
                "-ngl", str(c["llamacpp_ngl"]), "-t", str(c.get("llamacpp_hilos") or OLLAMA_NUM_THREAD),
                "--cache-ram", str(c["llamacpp_cache_ram_mb"]), "--slot-save-path", str(self.carpeta)]

    def vivo(self):
        try:
            return self.http.get(f"{self.url}/health", timeout=1, allow_redirects=False).status_code == 200
        except requests.RequestException:
            return False

    def arrancar(self, espera_s=120):
        with self._candado:
            if self.proceso is not None and self.proceso.poll() is None:
                return
            with socket.socket() as prueba:
                prueba.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                prueba.bind(("127.0.0.1", self.puerto))
            self.carpeta.mkdir(parents=True, exist_ok=True)
            os.makedirs("logs", exist_ok=True)
            ruta_log = Path("logs") / f"llama-server-{self.puerto}-{time.time_ns()}.log"
            self.proceso = subprocess.Popen(self.comando(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            env={**os.environ, "LLAMA_API_KEY": self._clave})
            def guardar(salida):
                with salida:
                    registrar(salida, ruta_log)
            self._hilo_log = threading.Thread(target=guardar, args=(self.proceso.stdout,), daemon=True)
            self._hilo_log.start()
            limite = time.monotonic() + espera_s
            while not self.vivo():
                if self.proceso.poll() is not None:
                    raise RuntimeError(f"llama-server se cerró al arrancar (ver {ruta_log})")
                if time.monotonic() > limite:
                    self.detener()
                    raise RuntimeError(f"llama-server no respondió en {espera_s} s")
                time.sleep(0.1)

    def congelar(self):
        """R07: detiene el servidor al instante (SIGSTOP) sin perder lo que lleva: no gasta CPU y conserva su RAM."""
        return self._señal(signal.SIGSTOP)

    def descongelar(self):
        return self._señal(signal.SIGCONT)

    def _señal(self, señal):
        proceso = self.proceso          # sin `_candado`: `arrancar` lo tiene tomado cuando llama a `detener`
        if proceso is None or proceso.poll() is not None:
            return False
        try:
            os.kill(proceso.pid, señal)
        except ProcessLookupError:
            return False
        return True

    def detener(self):
        self.descongelar()          # un proceso detenido no atiende SIGTERM hasta que lo despiertan
        if self.proceso is not None and self.proceso.poll() is None:
            self.proceso.terminate()
            try:
                self.proceso.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proceso.kill()
                self.proceso.wait()
        if self.proceso is not None:
            self._hilo_log.join(timeout=2)
        self.proceso = None
        self.http.close()

    def chat(self, model=None, messages=(), tools=None, stream=False, options=None, tool_choice=None, esquema=None, **_):
        self.arrancar()
        # enable_thinking=False: lo mismo que think=False en Ollama (las plantillas sin esa variable
        # la ignoran). Sin esto, los modelos razonadores (Qwen3.5, Bonsai 2) piensan antes de hablar.
        cuerpo = {"messages": a_openai(messages), "stream": bool(stream), "cache_prompt": True,
                  "chat_template_kwargs": {"enable_thinking": False}, **opciones_openai(options)}
        if esquema:
            cuerpo["response_format"] = {"type": "json_schema",
                                         "json_schema": {"name": "nota", "strict": True, "schema": esquema}}
        if tools:
            cuerpo["tools"] = tools
            if tool_choice:                 # "auto" | "required" | "none": no cambia el prompt (la caché sirve)
                cuerpo["tool_choice"] = tool_choice
        r = self.http.post(f"{self.url}/v1/chat/completions", json=cuerpo, stream=bool(stream),
                           allow_redirects=False, timeout=600)
        r.raise_for_status()
        if not stream:
            return respuesta_completa(r.json())
        return traducir_stream(_eventos_sse(r))

    def _slot(self, accion, archivo):
        r = self.http.post(f"{self.url}/slots/0?action={accion}", json={"filename": archivo},
                           allow_redirects=False, timeout=120)
        r.raise_for_status()
        return r.json()

    def calentar(self, system_prompt, few_shot, tools):
        """Deja listo el prompt fijo: lo restaura del disco si ya está guardado para este mismo
        prompt; si no, lo procesa (el arranque en frío) y lo guarda para la próxima vez.
        Devuelve {"restaurado": bool, "segundos": float, "archivo": str}."""
        self.arrancar()
        base = [{"role": "system", "content": system_prompt}, *few_shot]
        archivo = f"bmo-{clave_cache(self.modelo, self.config['llamacpp_ctx'], base, tools)}.bin"
        t0 = time.perf_counter()
        if (self.carpeta / archivo).is_file():
            try:
                self._slot("restore", archivo)
                return {"restaurado": True, "segundos": time.perf_counter() - t0, "archivo": archivo}
            except requests.RequestException as e:
                print(f"[LLM] No pude restaurar la caché ({e}); la rehago.", flush=True)
        self.chat(messages=[*base, {"role": "user", "content": "Hola"}], tools=tools,
                  options={"num_predict": 1, "temperature": 0})
        self._slot("save", archivo)
        os.utime(self.carpeta / archivo)
        return {"restaurado": False, "segundos": time.perf_counter() - t0, "archivo": archivo}


def _eventos_sse(respuesta):
    for linea in respuesta.iter_lines():
        if linea.startswith(b"data: ") and linea != b"data: [DONE]":
            yield json.loads(linea[6:])


_servidor = None
_candado = threading.Lock()


def servidor(config):
    """El llama-server compartido (se crea la primera vez; arranca en la primera llamada)."""
    global _servidor
    with _candado:
        if _servidor is None:
            _servidor = Servidor(config)
        return _servidor


_resumen = None
_trabajador = None
_charla = None


def es_charla(config, modelo):
    """¿Esta llamada es al modelo de la charla (`charla_modelo`, un GGUF aparte)?"""
    return bool(config.get("llm_backend") == "llamacpp" and config.get("charla_modelo")
                and modelo == config.get("charla_modelo"))


def servidor_charla(config):
    """Llama-server aparte (puerto llamacpp_puerto + 6) con el modelo que solo conversa (Tiny Aya,
    benchmarks/results/charla.md): Bonsai 2B sigue para router, tools y resúmenes porque es el más
    rápido, pero charla pobre («Es un gusto que te guste»)."""
    global _charla
    with _candado:
        if _charla is None:
            _charla = Servidor({**config, "llamacpp_modelo": config["charla_modelo"],
                                "llamacpp_puerto": int(config["llamacpp_puerto"]) + 6,
                                "llamacpp_cache_ram_mb": 256})
        return _charla


def es_resumen(config, modelo):
    """¿Esta llamada es al modelo de los resúmenes de búsqueda (`resumen_modelo`, un GGUF aparte)?"""
    return bool(config.get("llm_backend") == "llamacpp" and config.get("resumen_modelo")
                and modelo == config.get("resumen_modelo"))


def servidor_resumen(config):
    """Segundo llama-server (puerto llamacpp_puerto + 4) con el modelo de los resúmenes de búsqueda:
    Bonsai 2B decía «No encontré información» con 13 noticias delante; uno más grande resume mejor y
    el de siempre sigue rápido para lo demás."""
    global _resumen
    with _candado:
        if _resumen is None:
            _resumen = Servidor({**config, "llamacpp_modelo": config["resumen_modelo"],
                                 "llamacpp_puerto": int(config["llamacpp_puerto"]) + 4,
                                 "llamacpp_cache_ram_mb": 256})
        return _resumen


def servidor_trabajador(config):
    """Llama-server aparte (puerto llamacpp_puerto + 5) con el modelo de «encárgate de…»
    (`encargar_modelo`, core/trabajador.py). Se apaga al terminar cada encargo para soltar la RAM."""
    global _trabajador
    with _candado:
        if _trabajador is None:
            _trabajador = Servidor({**config, "llamacpp_modelo": config["encargar_modelo"],
                                    "llamacpp_puerto": int(config["llamacpp_puerto"]) + 5,
                                    "llamacpp_ctx": 4096, "baja_prioridad": True,
                                    "llamacpp_hilos": config.get("trabajador_hilos", 3),
                                    "llamacpp_cache_ram_mb": 0})
        return _trabajador


def detener():
    for s in (_servidor, _resumen, _trabajador, _charla):
        if s is not None:
            s.detener()
