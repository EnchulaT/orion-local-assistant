#!/usr/bin/env python3
"""Saca frases de BMO de episodios completos (voz ya separada de la música con separar_voz.py).

Pasos:
  1. Corta la voz del episodio en frases con Silero (el mismo `segmentar` de preparar.py).
  2. Huella de voz de cada frase (WeSpeaker ResNet34 vía sherpa-onnx) y similitud con la huella de
     BMO: el centroide de las frases que ya aceptaste en revision.json. Las frases de más de 3 s se
     miden también por mitades y cuenta la peor: así cae un tramo donde hablan BMO y otro seguido.
  3. Solo las frases con similitud >= --umbral se transcriben con whisper y se guardan como
     candidatas en clips/, clips16k/ y transcripciones.json (con "similitud" y "fuente": "episodio"),
     para revisarlas a oído con revisar.py y exportarlas con exportar.py como siempre.

Uso:
    voz_bmo/.venv-separar/bin/python voz_bmo/separar_voz.py --entrada voz_bmo/episodios \\
        --salida voz_bmo/datos/episodios_limpio --solo "Temporada 5 - 17"
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "Temporada 5 - 17" --informe   # solo cuenta minutos
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "Temporada 5 - 17"             # guarda candidatas
    ./venv/bin/python voz_bmo/revisar.py --orden similitud

Los episodios y todo lo que sale de ellos son audio con derechos: viven en voz_bmo/episodios/ y
voz_bmo/datos/, ambos fuera de git.
"""
import argparse
import contextlib
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from voz_bmo.preparar import (CLIPS, CLIPS16, DATOS, FRAME, FRAME_S, MARGEN_S, PROMPT_WHISPER,  # noqa: E402
                              SR_VAD, SR_VOZ, TRANSCRIPCIONES, guardar_wav, leer_audio, nombre_seguro,
                              segmentar)

EPISODIOS_LIMPIO = DATOS / "episodios_limpio"
REVISION = DATOS / "revision.json"
MODELO_HABLANTE = RAIZ / "models" / "hablante" / "wespeaker_en_voxceleb_resnet34.onnx"
UMBRAL = 0.72          # BMO contra su centroide: p5 0,79; otras voces (micrófono): máx 0,74
MITADES_DESDE_S = 3.0
UMBRALES_INFORME = (0.60, 0.65, 0.70, 0.72, 0.75, 0.80, 0.85)


class Huella:
    """Huella de voz (vector unitario) de un tramo de audio a 16 kHz."""

    def __init__(self, modelo=MODELO_HABLANTE, hilos=4):
        import sherpa_onnx
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(modelo), num_threads=hilos)
        self._ext = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)

    def __call__(self, audio16):
        s = self._ext.create_stream()
        s.accept_waveform(SR_VAD, np.asarray(audio16, np.float32))
        s.input_finished()
        v = np.array(self._ext.compute(s), np.float64)
        return v / (np.linalg.norm(v) or 1.0)


def similitud_frase(audio16, huella, centroide, mitades_desde_s=MITADES_DESDE_S):
    """Similitud de una frase con BMO. Si es larga, la peor entre la frase entera y sus dos mitades."""
    sims = [float(huella(audio16) @ centroide)]
    if len(audio16) >= mitades_desde_s * SR_VAD:
        medio = len(audio16) // 2
        sims += [float(huella(audio16[:medio]) @ centroide), float(huella(audio16[medio:]) @ centroide)]
    return min(sims)


def centroide_bmo(huella):
    """Centroide (unitario) de las frases aceptadas en revision.json que NO salieron de episodios."""
    from voz_bmo.preparar import leer_audio as _leer
    revision = json.loads(REVISION.read_text(encoding="utf-8"))
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    refs = [c for c, r in revision.items() if r["estado"] == "ok" and trans.get(c, {}).get("fuente") != "episodio"]
    if not refs:
        sys.exit("No hay frases aceptadas en revision.json para usar como referencia de BMO.")
    E = np.stack([huella(_leer(CLIPS16 / f"{c}.wav", SR_VAD)) for c in refs])
    c = E.sum(0)
    return c / np.linalg.norm(c), len(refs)


def probs_vad(a16):
    from audio.vad import SileroVAD
    vad = SileroVAD(str(RAIZ / "models" / "silero_vad.onnx"))
    return [vad.prob(a16[i:i + FRAME]) for i in range(0, len(a16) - FRAME + 1, FRAME)]


def tramos_de(probs, total_s, **opciones):
    return [(max(0.0, a * FRAME_S - MARGEN_S), min(total_s, b * FRAME_S + MARGEN_S))
            for a, b in segmentar(probs, **opciones)]


def frases_del_episodio(ruta):
    """[(t0, t1)] en segundos, con el margen de preparar.py, y el audio a 16 kHz."""
    a16 = leer_audio(ruta, SR_VAD)
    return tramos_de(probs_vad(a16), len(a16) / SR_VAD), a16


def ajustar_a_silencio(t, probs, radio=0.3):
    """Mueve el corte `t` (s) al frame de menor probabilidad de voz a menos de `radio` segundos."""
    i0, i1 = max(0, int((t - radio) / FRAME_S)), min(len(probs), int((t + radio) / FRAME_S) + 1)
    if i0 >= i1:
        return t
    return (i0 + int(np.argmin(probs[i0:i1]))) * FRAME_S + FRAME_S / 2


def refinar(ep, huella, trans, revision, umbral_ventana):
    """Segunda pasada sobre un episodio ya revisado: corta los tramos donde habla otro personaje.

    Huella: centroide de las frases de ESTE episodio que aprobaste (puede ser otro actor de voz).
    Devuelve [(t0, t1)] nuevos, sin tocar lo aprobado ni repetir lo que ya descartaste.
    """
    tramos_viejos, a16 = frases_del_episodio(ep)
    def rango(c):
        v = trans[c]
        return (v["inicio"], v["fin"]) if "inicio" in v else tramos_viejos[int(c.rsplit("_", 1)[-1])]
    aprobadas = [c for c, v in trans.items() if v.get("origen") == ep.name and revision.get(c, {}).get("estado") == "ok"]
    descartadas = [c for c, v in trans.items() if v.get("origen") == ep.name
                   and revision.get(c, {}).get("estado") == "descartado"]
    if len(aprobadas) < 5:
        sys.exit(f"Hacen falta al menos 5 frases aprobadas de {ep.name} para --refinar (hay {len(aprobadas)}).")
    E = np.stack([huella(leer_audio(CLIPS16 / f"{c}.wav", SR_VAD)) for c in aprobadas])
    centroide = E.sum(0) / np.linalg.norm(E.sum(0))
    refinadas_antes = [c for c, v in trans.items() if v.get("origen") == ep.name and "inicio" in v]
    ocupados = [rango(c) for c in aprobadas + refinadas_antes]
    probs = probs_vad(a16)
    W, H = int(VENTANA_S * SR_VAD), int(PASO_S * SR_VAD)
    nuevos = []
    for t0, t1 in tramos_de(probs, len(a16) / SR_VAD, min_silencio_s=SILENCIO_FINO_S):
        a = a16[int(t0 * SR_VAD):int(t1 * SR_VAD)]
        if len(a) < W:
            puntajes = [float(huella(a) @ centroide)]
            pedazos = [(0.0, len(a) / SR_VAD)] if puntajes[0] >= umbral_ventana and len(a) >= SR_VAD else []
        else:
            puntajes = [float(huella(a[i:i + W]) @ centroide) for i in range(0, len(a) - W + 1, H)]
            pedazos = pedazos_de_bmo(puntajes, PASO_S, VENTANA_S, umbral_ventana)
        for pa, pb in pedazos:
            x0 = t0 if pa == 0.0 else ajustar_a_silencio(t0 + pa, probs)
            x1 = t1 if abs(pb - (t1 - t0)) < 1e-6 else ajustar_a_silencio(t0 + pb, probs)
            if x1 - x0 >= 1.0:
                nuevos.append((round(x0, 2), round(x1, 2)))
    nuevos = quitar_solapados(nuevos, ocupados)
    return [t for t in nuevos if not any(iou(t, rango(c)) > 0.8 for c in descartadas)], len(aprobadas), a16


VENTANA_S, PASO_S = 1.0, 0.25      # ventanas para ubicar dónde habla BMO dentro de un tramo
UMBRAL_VENTANA = 0.70              # con la huella del mismo actor: BMO p10 0,78; otros p90 0,62
SILENCIO_FINO_S = 0.15             # pausa mínima para cortar en --refinar (0,35 en la pasada normal)


def pedazos_de_bmo(puntajes, paso, ventana, umbral=UMBRAL_VENTANA, min_s=1.0, unir_s=0.4):
    """Tramos [(a, b)] en segundos (relativos al tramo) donde las ventanas se parecen a BMO.

    La ventana i cubre [i·paso, i·paso + ventana]. Un grupo de ventanas seguidas sobre el umbral va
    de un paso antes del centro de la primera a un paso después del centro de la última (o hasta el
    borde si toca el inicio o el final). Se unen grupos separados por <= `unir_s` y se descartan los
    de menos de `min_s`.
    """
    n = len(puntajes)
    if n == 0:
        return []
    centro = lambda i: i * paso + ventana / 2
    grupos, i = [], 0
    while i < n:
        if puntajes[i] < umbral:
            i += 1
            continue
        k = i
        while k + 1 < n and puntajes[k + 1] >= umbral:
            k += 1
        a = 0.0 if i == 0 else centro(i) - paso
        b = (n - 1) * paso + ventana if k == n - 1 else centro(k) + paso
        grupos.append([a, b])
        i = k + 1
    if not grupos:
        return []
    unidos = [grupos[0]]
    for a, b in grupos[1:]:
        if a - unidos[-1][1] <= unir_s:
            unidos[-1][1] = b
        else:
            unidos.append([a, b])
    return [(a, b) for a, b in unidos if b - a >= min_s]


def quitar_solapados(tramos, ocupados):
    """Los tramos que no tocan ninguno de `ocupados` (ya aprobados, por ejemplo)."""
    return [(a, b) for a, b in tramos if not any(a < d and c < b for c, d in ocupados)]


def iou(x, y):
    inter = max(0.0, min(x[1], y[1]) - max(x[0], y[0]))
    union = max(x[1], y[1]) - min(x[0], y[0])
    return inter / union if union > 0 else 0.0


def minutos_por_umbral(puntos, umbrales=UMBRALES_INFORME):
    """{umbral: (frases, minutos)} con similitud >= umbral. `puntos`: [(similitud, duración_s)]."""
    return {u: (sum(1 for s, _ in puntos if s >= u), sum(d for s, d in puntos if s >= u) / 60) for u in umbrales}


def main():
    ap = argparse.ArgumentParser(description="Saca frases de BMO de episodios (voz ya separada).")
    ap.add_argument("--solo", help="procesar solo los episodios cuyo nombre contenga este texto")
    ap.add_argument("--umbral", type=float, default=UMBRAL, help=f"similitud mínima con BMO (por defecto {UMBRAL})")
    ap.add_argument("--informe", action="store_true", help="solo cuenta minutos por umbral; no guarda nada")
    ap.add_argument("--refinar", action="store_true",
                    help="segunda pasada sobre episodios ya revisados: corta donde habla otro personaje")
    ap.add_argument("--umbral-ventana", type=float, default=UMBRAL_VENTANA,
                    help=f"similitud mínima por ventana de 1 s en --refinar (por defecto {UMBRAL_VENTANA})")
    args = ap.parse_args()

    episodios = sorted(p for p in EPISODIOS_LIMPIO.glob("*.wav") if not args.solo or args.solo in p.name)
    if not episodios:
        sys.exit(f"No hay episodios separados en {EPISODIOS_LIMPIO} (corre antes separar_voz.py).")
    huella = Huella()
    centroide, n_refs = centroide_bmo(huella)
    print(f"Huella de BMO: centroide de {n_refs} frases aceptadas.", flush=True)
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8")) if TRANSCRIPCIONES.exists() else {}

    stt = None
    if not args.informe:
        from audio.fast_stt import FastWhisperSTT
        config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
        config["whisper_server_port"] = 8179
        with contextlib.redirect_stdout(sys.stderr):
            stt = FastWhisperSTT(config)
            stt.start_server()
    try:
        if args.refinar:
            revision = json.loads(REVISION.read_text(encoding="utf-8")) if REVISION.exists() else {}
            for ep in episodios:
                nuevos, n_ok, a16 = refinar(ep, huella, trans, revision, args.umbral_ventana)
                print(f"\n[{ep.name}] huella de {n_ok} frases aprobadas de este episodio; "
                      f"{len(nuevos)} pedazos nuevos de BMO ({sum(b - a for a, b in nuevos) / 60:.1f} min).", flush=True)
                a22 = leer_audio(ep, SR_VOZ)
                origen = "ep_" + nombre_seguro(ep.stem)
                previos = [c for c in trans if c.startswith(f"{origen}_r")]
                for k, (t0, t1) in enumerate(nuevos, start=len(previos)):
                    clip_id = f"{origen}_r{k:04d}"
                    guardar_wav(CLIPS / f"{clip_id}.wav", a22[int(t0 * SR_VOZ):int(t1 * SR_VOZ)], SR_VOZ)
                    ruta16 = CLIPS16 / f"{clip_id}.wav"
                    guardar_wav(ruta16, a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], SR_VAD)
                    with contextlib.redirect_stdout(sys.stderr):
                        texto = stt.transcribe(str(ruta16), prompt_override=PROMPT_WHISPER) or ""
                    trans[clip_id] = {"texto": texto, "duracion": round(t1 - t0, 2), "origen": ep.name,
                                      "fuente": "episodio", "inicio": t0, "fin": t1}
                    print(f"  {clip_id} ({t1 - t0:.1f} s): {texto}", flush=True)
                TRANSCRIPCIONES.write_text(json.dumps(trans, ensure_ascii=False, indent=1), encoding="utf-8")
            episodios = []
        for ep in episodios:
            if not args.informe and any(v.get("origen") == ep.name for v in trans.values()):
                print(f"[OK] {ep.name} ya procesado.")
                continue
            tramos, a16 = frases_del_episodio(ep)
            puntos = []
            for t0, t1 in tramos:
                puntos.append((similitud_frase(a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], huella, centroide), t1 - t0))
            print(f"\n[{ep.name}] {len(a16) / SR_VAD / 60:.1f} min de audio, {len(tramos)} frases "
                  f"({sum(d for _, d in puntos) / 60:.1f} min con voz).")
            print("  similitud >= | frases | minutos")
            for u, (n, m) in minutos_por_umbral(puntos).items():
                print(f"     {u:.2f}     | {n:5d} | {m:5.1f}" + ("   <- umbral" if abs(u - args.umbral) < 1e-9 else ""))
            if args.informe:
                continue
            a22 = leer_audio(ep, SR_VOZ)
            CLIPS.mkdir(parents=True, exist_ok=True)
            CLIPS16.mkdir(parents=True, exist_ok=True)
            origen = "ep_" + nombre_seguro(ep.stem)
            guardadas = 0
            for n, ((t0, t1), (sim, dur)) in enumerate(zip(tramos, puntos)):
                if sim < args.umbral:
                    continue
                clip_id = f"{origen}_{n:04d}"
                guardar_wav(CLIPS / f"{clip_id}.wav", a22[int(t0 * SR_VOZ):int(t1 * SR_VOZ)], SR_VOZ)
                ruta16 = CLIPS16 / f"{clip_id}.wav"
                guardar_wav(ruta16, a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], SR_VAD)
                with contextlib.redirect_stdout(sys.stderr):
                    texto = stt.transcribe(str(ruta16), prompt_override=PROMPT_WHISPER) or ""
                trans[clip_id] = {"texto": texto, "duracion": round(dur, 2), "origen": ep.name,
                                  "similitud": round(sim, 3), "fuente": "episodio"}
                guardadas += 1
                print(f"  {clip_id} ({dur:.1f} s, sim {sim:.2f}): {texto}", flush=True)
            TRANSCRIPCIONES.write_text(json.dumps(trans, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  -> {guardadas} candidatas guardadas.")
    finally:
        if stt is not None:
            with contextlib.redirect_stdout(sys.stderr):
                stt.stop_server()
    if not args.informe:
        print("\nSiguiente: ./venv/bin/python voz_bmo/revisar.py --orden similitud")


if __name__ == "__main__":
    main()
