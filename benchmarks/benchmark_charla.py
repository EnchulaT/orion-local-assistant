#!/usr/bin/env python3
"""¿Qué modelo pequeño charla mejor en español sin perder velocidad? (2026-12-12)

Idea: Bonsai 2B sigue de modelo principal (router, tools, resúmenes) y un modelo aparte solo para la
charla. Cada GGUF se arranca en su llama-server con el system prompt real del agente y responde a las
mismas frases de charla. Mide primer token, velocidad y RAM del proceso (VmRSS de llama-server).

Salidas en benchmarks/results/:
  - charla.md: tabla de velocidad y RAM + todas las respuestas, con el nombre de cada modelo;
  - charla_ciega.md: las mismas respuestas barajadas con letras (A, B, C…) para calificar la calidad
    sin saber de quién es cada una (1 a 5); la clave queda en charla_clave.json.

Uso:
    ./venv/bin/python benchmarks/benchmark_charla.py --modelos models/llm/Ternary-Bonsai-2-2B-Q2_0.gguf \\
        models/llm/tiny-aya-global-q4_k_m.gguf models/llm/Trinity-Nano-Preview-Q3_K_M.gguf
"""
import argparse
from statistics import median
import json
import random
import string
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core.config import load_config  # noqa: E402
from core.estilo import FiltroFrases  # noqa: E402
from core.text_split import dividir_para_tts  # noqa: E402
from llm import llamacpp  # noqa: E402
from llm.prompts import PROMPT_CHARLA  # noqa: E402
from llm.opciones import OLLAMA_OPTIONS_CHAT  # noqa: E402

FRASES = [
    "hola, ¿cómo estás?",
    "hoy estoy cansada, dormí muy poco",
    "acabo de terminar un parcial de cálculo y creo que me fue mal",
    "me gusta mucho la salsa, sobre todo la de Grupo Niche",
    "qué opinas de los gatos",
    "estoy aburrida, cuéntame algo interesante",
    "¿tú qué harías un domingo lluvioso en Cali?",
    "mi hermano no me contesta los mensajes y me preocupa",
    "¿por qué el cielo es azul?",
    "dame un consejo para concentrarme estudiando",
    "¿qué es lo que más te gusta de hablar conmigo?",
    "estoy pensando en aprender a tocar guitarra",
]


# Cada modelo recibe la misma conversación previa, sin datos del usuario.
DIALOGOS = [
    ("Voy a aprender guitarra con una prestada.", "Podés practicar cambios de acordes despacio.",
     "Solo tengo diez minutos al día. ¿Cómo los reparto?"),
    ("Mi gata se llama Nube.", "Qué nombre tan bonito.", "¿Recuerdas cómo se llama?"),
    ("El parcial es el martes.", "Podemos organizar un repaso.",
     "Me equivoqué, es el jueves. ¿Qué día te queda anotado en esta conversación?"),
    ("Quiero preparar algo sin horno ni lácteos.", "Podrías hacer una ensalada de garbanzos.",
     "Mejor algo caliente, ¿qué otra opción hay?"),
    ("Estoy frustrada porque no me salió el dibujo.", "Podemos mirar qué parte te costó más.",
     "Ahora solo quiero que me escuches, sin consejos."),
    ("No quiero que busques nada en internet.", "De acuerdo, podemos pensarlo aquí.",
     "Dame dos ideas para entretenerme sin salir de casa."),
]


def rss_gb(proceso):
    try:
        with open(f"/proc/{proceso.pid}/status") as f:
            for linea in f:
                if linea.startswith("VmRSS:"):
                    return int(linea.split()[1]) / 1024 ** 2
    except (OSError, AttributeError):
        pass
    return 0.0


def hablar(servidor, sistema, frase, historial=()):
    t0 = time.perf_counter()
    primero, partes, fin = None, [], {}
    mensajes = [{"role": "system", "content": sistema}, *historial, {"role": "user", "content": frase}]
    for ev in servidor.chat(messages=mensajes, stream=True, options=OLLAMA_OPTIONS_CHAT):
        trozo = (ev.get("message") or {}).get("content") or ""
        if trozo and primero is None:
            primero = time.perf_counter() - t0
        partes.append(trozo)
        if ev.get("done"):
            fin = ev
    total = time.perf_counter() - t0
    texto = "".join(partes).strip()
    tokens = fin.get("eval_count") or len(texto.split()) * 1.3
    return texto, fin.get("done_reason") == "length", primero or total, total, tokens / max(0.01, total - (primero or 0))


def dicho(texto, cortado=False):
    """Lo que de verdad se diría tras el filtro de estilo (core/estilo.py)."""
    frases, resto = dividir_para_tts(texto + " ", False, 0)
    if cortado and frases:
        resto = ""
    filtro = FiltroFrases(1)
    return " ".join(f for f in frases + ([resto] if resto.strip() else []) if filtro.pasa(f)).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="+", required=True)
    ap.add_argument("--prompt", type=Path, help="instrucciones alternativas para esta prueba local")
    ap.add_argument("--historial", action="store_true", help="evalúa seguimientos con un intercambio previo fijo")
    ap.add_argument("--ngl", type=int, default=None)
    ap.add_argument("--puerto", type=int, default=8310)
    ap.add_argument("--salida", type=Path, default=RAIZ / "benchmarks" / "results")
    args = ap.parse_args()
    config = load_config()
    if args.ngl is not None:
        config["llamacpp_ngl"] = args.ngl
    sistema = args.prompt.read_text(encoding="utf-8").strip() if args.prompt else PROMPT_CHARLA
    casos = DIALOGOS if args.historial else [(None, None, frase) for frase in FRASES]

    filas, respuestas, cortes = [], {}, set()
    for modelo in args.modelos:
        nombre = Path(modelo).stem
        srv = llamacpp.Servidor({**config, "llamacpp_modelo": modelo, "llamacpp_puerto": args.puerto,
                                 "llamacpp_cache_ram_mb": 0})
        print(f"\nArrancando {nombre}...", flush=True)
        t0 = time.perf_counter()
        srv.arrancar()
        carga = time.perf_counter() - t0
        try:
            hablar(srv, sistema, "hola")                      # procesa el system prompt una vez
            ttfts, vels, preguntas = [], [], 0
            for anterior, respuesta, frase in casos:
                historial = []
                if anterior:
                    historial = [{"role": "user", "content": anterior},
                                 {"role": "assistant", "content": respuesta}]
                texto, cortado, ttft, total, vel = hablar(srv, sistema, frase, historial)
                if cortado:
                    cortes.add((frase, nombre))
                ttfts.append(ttft)
                vels.append(vel)
                preguntas += texto.rstrip().endswith("?")
                respuestas.setdefault(frase, {})[nombre] = texto
                print(f"  {frase[:40]:40s} TTFT {ttft:4.1f} s  {vel:5.1f} tok/s\n    → {texto}", flush=True)
            ram = rss_gb(srv.proceso)
        finally:
            srv.detener()
        filas.append((nombre, carga, median(ttfts), max(ttfts), sum(vels) / len(vels), ram, preguntas))

    res = args.salida
    res.mkdir(parents=True, exist_ok=True)
    origen = args.prompt.name if args.prompt else "PROMPT_CHARLA"
    lineas = ["# Charla: modelos pequeños en español", "",
              f"`benchmarks/benchmark_charla.py`, {time.strftime('%Y-%m-%d %H:%M')}, "
              f"llamacpp_ngl={config.get('llamacpp_ngl')}, {len(casos)} frases, {origen} y OLLAMA_OPTIONS_CHAT.", "",
              "| modelo | arranque s | TTFT mediana s | TTFT peor s | tok/s | RAM GB | terminan en «?» |",
              "|---|---|---|---|---|---|---|"]
    lineas += [f"| {n} | {c:.1f} | {m:.2f} | {p:.2f} | {v:.1f} | {r:.2f} | {q}/{len(casos)} |"
               for n, c, m, p, v, r, q in filas]
    for nombre, *_ in filas:
        cantidad = sum(n == nombre for _, n in cortes)
        lineas += ["", f"{nombre} alcanzó el límite de generación en {cantidad}/{len(casos)} respuestas."]
    lineas += ["", "## Respuestas sin filtrar", ""]
    contextos = {f: f"Usuario — {a}\n\nAsistente — {r}\n" for a, r, f in casos if a}
    for frase, por_modelo in respuestas.items():
        if frase in contextos:
            lineas.append(contextos[frase])
        lineas.append(f"### «{frase}»\n")
        lineas += [f"**{n}:** {t}\n" for n, t in por_modelo.items()]
    (res / "charla.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")

    # Versión ciega para calificar la calidad.
    clave, ciega = {}, ["# Charla a ciegas", "",
                        "Califica cada respuesta de 1 (mala) a 5 (como hablaría una amiga): naturalidad, español, "
                        "si responde a lo que dijiste y si suena bien dicha en voz alta. Se muestra lo que diría "
                        "el asistente (ya sin las preguntas de cierre que filtra core/estilo.py).", ""]
    for i, (frase, por_modelo) in enumerate(respuestas.items(), 1):
        nombres = list(por_modelo)
        random.shuffle(nombres)
        clave[frase] = dict(zip(string.ascii_uppercase, nombres))
        ciega.append(f"## {i}. «{frase}»\n")
        if frase in contextos:
            ciega.append("Intercambio anterior\n\n" + contextos[frase])
        ciega += [f"- **{letra}** (nota: __): {dicho(por_modelo[n], (frase, n) in cortes)}" for letra, n in clave[frase].items()]
        ciega.append("")
    (res / "charla_ciega.md").write_text("\n".join(ciega) + "\n", encoding="utf-8")
    (res / "charla_clave.json").write_text(json.dumps(clave, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nGuardado en {res / 'charla.md'} y {res / 'charla_ciega.md'}")


if __name__ == "__main__":
    main()
