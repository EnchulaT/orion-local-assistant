#!/usr/bin/env python3
"""¿Cuánto demora la respuesta la memoria? Tiempo hasta el primer token (TTFT) del camino de charla.

Compara, con el system prompt real y el LLM de config (llama-server si "llm_backend": "llamacpp"):
  - antes:   2 turnos de contexto, sin datos de la memoria larga.
  - después: 3 turnos de contexto + 3 datos de la memoria pegados al mensaje.
  - después sin extraer: lo mismo, sin la llamada de extracción entre turnos.
  - después: con la llamada de extracción en segundo plano (core/memoria_auto) entre turno y turno,
    para ver si le quita la caché al turno siguiente.
Simula una conversación de 6 turnos con la ventana deslizante del agente. También mide cuánto tarda
la extracción misma y la búsqueda en SQLite.

Uso (sin el agente corriendo: compiten por la CPU):
    ./venv/bin/python benchmarks/benchmark_memoria.py
"""
import statistics
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

RONDAS = 2
# Una conversación de 6 turnos (las respuestas son fijas: solo se mide el primer token).
CONVERSACION = [
    ("me encanta cocinar los domingos", "¡Qué bien! Cocinar en domingo es un buen plan."),
    ("ayer hice arepas con queso", "Suenan deliciosas. ¿Les pusiste mantequilla?"),
    ("sí, y un poco de sal", "Perfecto, así quedan mejor."),
    ("mi hermana viene a visitarme el sábado", "¡Qué chévere! ¿Qué van a hacer?"),
    ("no sé, tal vez salir a comer", "Buena idea, hay buenos sitios en Cali."),
    ("¿qué me recomiendas cocinar este fin de semana?", ""),
]
DATOS = ["Le gusta cocinar los domingos.", "Es alérgica al maní.", "Su hermana se llama Ana.",
         "Vive en Cali.", "Le gusta el café sin azúcar."]


def ventana(i, turnos):
    msgs = []
    for u, a in CONVERSACION[max(0, i - turnos):i]:
        msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    return msgs


def ttft(chat, modelo, mensajes, opciones):
    t0 = time.perf_counter()
    stream = chat(model=modelo, messages=mensajes, stream=True, options=opciones)
    try:
        for chunk in stream:
            if ((chunk.get("message") or {}).get("content") or "").strip():
                return (time.perf_counter() - t0) * 1000
    finally:
        cerrar = getattr(stream, "close", None)
        if cerrar:
            cerrar()
    return (time.perf_counter() - t0) * 1000


def main():
    import contextlib
    from core import memoria_auto, memoria_larga
    limpiar = memoria_auto.limpiar_respuesta
    from core.config import load_config
    from llm import client
    from llm.contexto import preparar_llm
    from llm.opciones import OLLAMA_OPTIONS_CHAT

    config = load_config()
    client.configurar(config)
    with contextlib.redirect_stdout(sys.stderr):
        system = preparar_llm(config).system_prompt
    modelo, chat = config["text_model"], client.ollama_chat_safe
    sistema = {"role": "system", "content": system}

    ruta = Path(tempfile.mkdtemp()) / "m.db"
    for d in DATOS:
        memoria_larga.recordar(d, ruta, origen="auto")
    t0 = time.perf_counter()
    for _ in range(100):
        recuerdos = memoria_larga.buscar(CONVERSACION[-1][0], 3, ruta)
    busqueda_ms = (time.perf_counter() - t0) * 10

    def llm_corto(contenido):
        r = chat(model=modelo, stream=False, messages=[sistema, {"role": "user", "content": contenido}],
                 options={**OLLAMA_OPTIONS_CHAT, "temperature": 0, "num_predict": 40})
        return r["message"]["content"]

    # Simula la conversación turno a turno, como el agente: «antes» = 2 turnos de contexto y sin
    # memoria; «después» = 3 turnos, datos de la memoria en el mensaje y, entre turno y turno, la
    # llamada de extracción en segundo plano (forzada en todos, el peor caso).
    res = {"antes": [], "despues_sin_extraer": [], "despues": [], "extraccion": []}
    dato = None
    for _ in range(RONDAS):
        for caso, turnos, con_memoria, extraer in (("antes", 2, False, False), ("despues_sin_extraer", 3, True, False),
                                                   ("despues", 3, True, True)):
            ttft(chat, modelo, [sistema, {"role": "user", "content": "Hola"}], OLLAMA_OPTIONS_CHAT)
            for i, (u, _a) in enumerate(CONVERSACION):
                contenido = memoria_larga.con_recuerdos(u, memoria_larga.buscar(u, 3, ruta)) if con_memoria else u
                res[caso].append(ttft(chat, modelo, [sistema, *ventana(i, turnos),
                                                     {"role": "user", "content": contenido}], OLLAMA_OPTIONS_CHAT))
                if extraer:
                    t0 = time.perf_counter()
                    dato = limpiar(llm_corto(memoria_auto.pedido(u)))
                    res["extraccion"].append((time.perf_counter() - t0) * 1000)

    print(f"# Memoria: impacto en el tiempo de respuesta\n\nModelo: `{config.get('llamacpp_modelo') or modelo}` "
          f"({config.get('llm_backend', 'ollama')}). Conversación de {len(CONVERSACION)} turnos, {RONDAS} rondas.\n")
    print("| caso | TTFT mediana (ms) | min–max |\n|---|---|---|")
    for k, v in res.items():
        print(f"| {k} | {statistics.median(v):.0f} | {min(v):.0f}–{max(v):.0f} |")
    print(f"\nBúsqueda en SQLite: {busqueda_ms:.2f} ms. Datos al caso: {recuerdos}. Última extracción: {dato!r}")


if __name__ == "__main__":
    try:
        main()
    finally:
        from llm import llamacpp
        llamacpp.detener()      # sin esto el llama-server queda vivo y ocupa el puerto del agente
