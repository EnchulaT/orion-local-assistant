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
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "Temporada 7 - 14"            # una pasada por ventanas
    ./venv/bin/python voz_bmo/revisar.py --solo ep_                                # revisar a oído
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "Temporada 7 - 14" --refinar   # opcional: 2.ª pasada
    ./venv/bin/python voz_bmo/extraer_bmo.py --solo "..." --por-frase --informe    # método anterior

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


def centroide_bmo(huella, con_episodios=False):
    """Centroide (unitario) de las frases aceptadas en revision.json (por defecto sin las de episodios)."""
    from voz_bmo.preparar import leer_audio as _leer
    revision = json.loads(REVISION.read_text(encoding="utf-8"))
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8"))
    refs = [c for c, r in revision.items() if r["estado"] == "ok" and c in trans
            and (con_episodios or trans[c].get("fuente") != "episodio")]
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
    nuevos = quitar_solapados(pedazos_por_ventanas(a16, huella, centroide, umbral_ventana), ocupados)
    return [t for t in nuevos if not any(iou(t, rango(c)) > 0.8 for c in descartadas)], len(aprobadas), a16


def pedazos_por_ventanas(a16, huella, centroide, umbral):
    """[(t0, t1)] de un episodio donde habla BMO: tramos con pausas de 0,15 s y, dentro de cada uno,
    solo las ventanas de 1 s parecidas a BMO (cortes ajustados al punto más silencioso)."""
    probs = probs_vad(a16)
    W, H = int(VENTANA_S * SR_VAD), int(PASO_S * SR_VAD)
    nuevos = []
    for t0, t1 in tramos_de(probs, len(a16) / SR_VAD, min_silencio_s=SILENCIO_FINO_S):
        a = a16[int(t0 * SR_VAD):int(t1 * SR_VAD)]
        if len(a) < W:
            pedazos = [(0.0, len(a) / SR_VAD)] if len(a) >= SR_VAD and float(huella(a) @ centroide) >= umbral else []
        else:
            puntajes = [float(huella(a[i:i + W]) @ centroide) for i in range(0, len(a) - W + 1, H)]
            pedazos = pedazos_de_bmo(puntajes, PASO_S, VENTANA_S, umbral)
        for pa, pb in pedazos:
            x0 = t0 if pa == 0.0 else ajustar_a_silencio(t0 + pa, probs)
            x1 = t1 if abs(pb - (t1 - t0)) < 1e-6 else ajustar_a_silencio(t0 + pb, probs)
            if x1 - x0 >= 1.0:
                nuevos.append((round(x0, 2), round(x1, 2)))
    return nuevos


# Filtro automático de candidatas (medido sobre 100 clips revisados de T5·17: quita 18, todos
# descartados por el usuario, y ninguno aprobado).
INTERJECCIONES = {"ah", "oh", "uh", "eh", "wow", "uy", "ay", "hmm", "mm", "un", "ja", "je", "jo"}
PALABRAS_INGLES = {"the", "you", "my", "i", "so", "baby", "with", "and", "is", "it", "fight", "request",
                   "cookie", "wow", "oh"}


def motivo_descarte(texto):
    """Por qué una candidata no sirve sin tener que oírla, o None si hay que oírla."""
    from core.alucinaciones import FRAGMENTOS, FRASES_EXACTAS, normalizar
    p = normalizar(texto or "").split()
    plano = " ".join(p)
    if not p:
        return "sin texto"
    if plano in FRASES_EXACTAS or any(f in plano for f in FRAGMENTOS) or "suscrib" in plano:
        return "alucinación de whisper"
    mas = max(p.count(w) for w in set(p))
    if mas >= 3 and mas / len(p) >= 0.5:
        return "repetición"
    if all(w in INTERJECCIONES for w in p):
        return "interjección"
    if sum(w in PALABRAS_INGLES for w in p) / len(p) >= 0.5:
        return "inglés"
    return None


VENTANA_S, PASO_S = 1.0, 0.25      # ventanas para ubicar dónde habla BMO dentro de un tramo
UMBRAL_VENTANA = 0.70              # --refinar, huella del mismo actor: BMO p10 0,78; otros p90 0,62
UMBRAL_VENTANA_GENERAL = 0.68      # pasada normal, huella de todo lo aprobado: BMO ~90-96 %, otros ~5-9 %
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


def guardar_candidatas(tramos, ep, sufijo, a16, stt, trans, revision, extra=None):
    """Guarda y transcribe cada tramo como candidata; las que el filtro descarta quedan en
    revision.json con "auto" (para auditarlas con revisar.py --todo). Devuelve cuántas quedan por oír."""
    a22 = leer_audio(ep, SR_VOZ)
    CLIPS.mkdir(parents=True, exist_ok=True)
    CLIPS16.mkdir(parents=True, exist_ok=True)
    origen = "ep_" + nombre_seguro(ep.stem)
    previos = sum(1 for c in trans if c.startswith(f"{origen}_{sufijo}"))
    por_oir = 0
    for k, (t0, t1) in enumerate(tramos, start=previos):
        clip_id = f"{origen}_{sufijo}{k:04d}"
        guardar_wav(CLIPS / f"{clip_id}.wav", a22[int(t0 * SR_VOZ):int(t1 * SR_VOZ)], SR_VOZ)
        ruta16 = CLIPS16 / f"{clip_id}.wav"
        guardar_wav(ruta16, a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], SR_VAD)
        with contextlib.redirect_stdout(sys.stderr):
            texto = stt.transcribe(str(ruta16), prompt_override=PROMPT_WHISPER) or ""
        trans[clip_id] = {"texto": texto, "duracion": round(t1 - t0, 2), "origen": ep.name,
                          "fuente": "episodio", "inicio": t0, "fin": t1, **((extra or {}).get(k - previos, {}))}
        motivo = motivo_descarte(texto)
        if motivo:
            revision[clip_id] = {"estado": "descartado", "texto": texto, "auto": motivo}
        else:
            por_oir += 1
        print(f"  {clip_id} ({t1 - t0:.1f} s): {texto}" + (f"   [auto: {motivo}]" if motivo else ""), flush=True)
    TRANSCRIPCIONES.write_text(json.dumps(trans, ensure_ascii=False, indent=1), encoding="utf-8")
    # Releer antes de escribir: revisar.py puede haber guardado mientras extraíamos (el episodio
    # tarda minutos) y pisar el archivo con la copia leída al inicio borraría esa revisión.
    actual = json.loads(REVISION.read_text(encoding="utf-8")) if REVISION.exists() else {}
    for clip, r in revision.items():
        actual.setdefault(clip, r)
    revision.clear()
    revision.update(actual)
    REVISION.write_text(json.dumps(revision, ensure_ascii=False, indent=1), encoding="utf-8")
    return por_oir


def main():
    ap = argparse.ArgumentParser(description="Saca frases de BMO de episodios (voz ya separada).")
    ap.add_argument("--solo", help="procesar solo los episodios cuyo nombre contenga este texto")
    ap.add_argument("--refinar", action="store_true",
                    help="segunda pasada sobre un episodio ya revisado, con la huella de SUS frases aprobadas")
    ap.add_argument("--por-frase", action="store_true",
                    help="método anterior: frase entera contra la huella (con --umbral)")
    ap.add_argument("--umbral", type=float, default=UMBRAL, help=f"--por-frase: similitud mínima ({UMBRAL})")
    ap.add_argument("--informe", action="store_true", help="--por-frase: solo cuenta minutos por umbral")
    ap.add_argument("--umbral-ventana", type=float, default=None,
                    help=f"similitud mínima por ventana de 1 s (por defecto {UMBRAL_VENTANA_GENERAL}; "
                         f"{UMBRAL_VENTANA} con --refinar)")
    args = ap.parse_args()

    episodios = sorted(p for p in EPISODIOS_LIMPIO.glob("*") if p.suffix.lower() in {".wav", ".flac"}
                       and (not args.solo or args.solo in p.name))  # .flac: separados en Kaggle
    if not episodios:
        sys.exit(f"No hay episodios separados en {EPISODIOS_LIMPIO} (corre antes separar_voz.py).")
    huella = Huella()
    trans = json.loads(TRANSCRIPCIONES.read_text(encoding="utf-8")) if TRANSCRIPCIONES.exists() else {}
    revision = json.loads(REVISION.read_text(encoding="utf-8")) if REVISION.exists() else {}

    stt = None
    if not args.informe:
        from audio.stt_whisper import WhisperSTT
        config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
        config["whisper_server_port"] = 8179
        with contextlib.redirect_stdout(sys.stderr):
            stt = WhisperSTT(config)
            stt.start_server()
    try:
        if args.refinar:
            umbral = args.umbral_ventana or UMBRAL_VENTANA
            for ep in episodios:
                nuevos, n_ok, a16 = refinar(ep, huella, trans, revision, umbral)
                print(f"\n[{ep.name}] huella de {n_ok} frases aprobadas de este episodio; "
                      f"{len(nuevos)} pedazos nuevos ({sum(b - a for a, b in nuevos) / 60:.1f} min).", flush=True)
                n = guardar_candidatas(nuevos, ep, "r", a16, stt, trans, revision)
                print(f"  -> {n} para oír (el resto lo descartó el filtro).")
        elif args.por_frase:
            centroide, n_refs = centroide_bmo(huella)
            print(f"Huella de BMO: centroide de {n_refs} frases aceptadas.", flush=True)
            for ep in episodios:
                tramos, a16 = frases_del_episodio(ep)
                puntos = [(similitud_frase(a16[int(t0 * SR_VAD):int(t1 * SR_VAD)], huella, centroide), t1 - t0)
                          for t0, t1 in tramos]
                print(f"\n[{ep.name}] {len(a16) / SR_VAD / 60:.1f} min, {len(tramos)} frases.")
                for u, (n, m) in minutos_por_umbral(puntos).items():
                    print(f"     {u:.2f}     | {n:5d} | {m:5.1f}" + ("   <- umbral" if abs(u - args.umbral) < 1e-9 else ""))
                if not args.informe:
                    elegidos = [t for t, (sim, _) in zip(tramos, puntos) if sim >= args.umbral]
                    sims = {k: {"similitud": round(sim, 3)} for k, (sim, _) in
                            enumerate(p for p in puntos if p[0] >= args.umbral)}
                    guardar_candidatas(elegidos, ep, "f", a16, stt, trans, revision, sims)
        else:
            umbral = args.umbral_ventana or UMBRAL_VENTANA_GENERAL
            centroide, n_refs = centroide_bmo(huella, con_episodios=True)
            print(f"Huella de BMO: centroide de {n_refs} frases aprobadas (dataset + episodios).", flush=True)
            for ep in episodios:
                if any(v.get("origen") == ep.name for v in trans.values()):
                    print(f"[OK] {ep.name} ya procesado (para otra pasada: --refinar).")
                    continue
                a16 = leer_audio(ep, SR_VAD)
                tramos = pedazos_por_ventanas(a16, huella, centroide, umbral)
                print(f"\n[{ep.name}] {len(a16) / SR_VAD / 60:.1f} min de audio -> {len(tramos)} pedazos de BMO "
                      f"({sum(b - a for a, b in tramos) / 60:.1f} min).", flush=True)
                n = guardar_candidatas(tramos, ep, "v", a16, stt, trans, revision)
                print(f"  -> {n} para oír (el resto lo descartó el filtro).")
    finally:
        if stt is not None:
            with contextlib.redirect_stdout(sys.stderr):
                stt.stop_server()
    if not args.informe:
        print("\nSiguiente: ./venv/bin/python voz_bmo/revisar.py --solo ep_")


if __name__ == "__main__":
    main()
