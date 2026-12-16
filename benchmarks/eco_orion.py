"""A09: eco residual de la cancelación de eco (AEC) con música, vídeo y voz cercana.

Es una sesión guiada con el usuario. Captura A LA VEZ, solo en memoria y sin reenviar nada a la salida:
  - mic:  el micrófono crudo (sin cancelación),
  - aec:  `bmo_ec_source` (el micrófono tras la cancelación de eco de PipeWire),
  - ref:  el monitor de la salida (lo que de verdad suena por los parlantes).
No guarda audio (solo métricas) ni cambia ninguna configuración del sistema.

    ./venv/bin/python -m benchmarks.eco_orion --preparar     # comprueba todo y muestra el guion
    ./venv/bin/python -m benchmarks.eco_orion                # la sesión (Orión cerrado)
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

HZ = 16000
VENTANA = int(0.05 * HZ)                    # 50 ms
SESION = [                                  # (clave, qué hace el usuario)
    ("silencio", "Nada suena y no hablas.", False),
    ("musica", "Pon MÚSICA (Spotify) al volumen que usas normalmente. No hables.", False),
    ("video", "Pon un VÍDEO (YouTube) con voces. No hables.", False),
    ("voz", "Sin música ni vídeo: di en voz normal, cerca del micrófono, «uno, dos, tres…» sin parar.", True),
    ("voz_musica", "Música sonando y tú diciendo «uno, dos, tres…» sin parar.", True),
    ("voz_video", "Vídeo sonando y tú diciendo «uno, dos, tres…» sin parar.", True),
]
SEGUNDOS = 12
# Criterios que se reportan (no cambian la configuración): rechazo mínimo del eco y pérdida máxima de voz.
RECHAZO_MIN_DB = 15.0
PERDIDA_VOZ_MAX_DB = 6.0
REALIMENTACION_DB = 12.0                    # el nivel de la fuente sube tanto dentro de una misma fase


def dbfs(x):
    return 20 * np.log10(max(float(x), 1e-9))


def rms_ventanas(senal):
    n = len(senal) // VENTANA
    if n == 0:
        return np.zeros(1)
    return np.sqrt((senal[:n * VENTANA].astype(np.float64).reshape(n, VENTANA) ** 2).mean(axis=1))


def nivel(senal, voz):
    """dBFS de una fase: la mediana de las ventanas (eco/ruido continuo) o su percentil 90 (voz con pausas)."""
    r = rms_ventanas(senal)
    return dbfs(np.percentile(r, 90) if voz else np.median(r))


def correlacion(a, b, max_lag_s=0.3):
    """Correlación normalizada máxima entre a y b buscando el desfase (el eco llega con retardo)."""
    from scipy.signal import correlate
    n = min(len(a), len(b))
    if n < VENTANA:
        return 0.0
    a, b = a[:n].astype(np.float64) - a[:n].mean(), b[:n].astype(np.float64) - b[:n].mean()
    d = float(np.sqrt((a ** 2).sum() * (b ** 2).sum()))
    if not d:
        return 0.0
    c = correlate(a, b, mode="full", method="fft")
    centro, lag = n - 1, int(max_lag_s * HZ)
    return float(np.max(np.abs(c[centro - lag:centro + lag + 1])) / d)


def crece(senal):
    """dB que sube la fuente del primer al último cuarto de la fase (señal de realimentación)."""
    r = rms_ventanas(senal)
    q = max(1, len(r) // 4)
    return dbfs(np.median(r[-q:])) - dbfs(np.median(r[:q]))


def analizar_fase(clave, voz, senales):
    """Métricas de una fase a partir de {'mic','aec','ref'} (float32 en [-1, 1], 16 kHz)."""
    out = {"fase": clave, "voz": voz}
    for fuente, s in senales.items():
        out[f"{fuente}_dbfs"] = round(nivel(s, voz), 1)
        out[f"{fuente}_pico"] = round(float(np.max(np.abs(s))) if len(s) else 0.0, 3)
    out["rechazo_db"] = round(out["mic_dbfs"] - out["aec_dbfs"], 1)
    out["corr_mic_ref"] = round(correlacion(senales["mic"], senales["ref"]), 3)
    out["corr_aec_ref"] = round(correlacion(senales["aec"], senales["ref"]), 3)
    out["crece_aec_db"] = round(crece(senales["aec"]), 1)
    out["realimentacion"] = bool(out["crece_aec_db"] >= REALIMENTACION_DB and out["aec_pico"] > 0.5)
    return out


def veredicto(fases):
    """Resumen de la sesión: rechazo del eco por fuente, voz conservada y realimentación."""
    f = {x["fase"]: x for x in fases}
    v = {"rechazo_musica_db": None, "rechazo_video_db": None, "perdida_voz_db": {}, "realimentacion": False}
    base = f.get("silencio")
    for clave, destino in (("musica", "rechazo_musica_db"), ("video", "rechazo_video_db")):
        if clave in f:
            v[destino] = f[clave]["rechazo_db"]
    if "voz" in f:
        for clave in ("voz_musica", "voz_video"):
            if clave in f:       # lo que baja la voz al pasar por la cancelación, con y sin fondo
                v["perdida_voz_db"][clave] = round(f[clave]["mic_dbfs"] - f[clave]["aec_dbfs"], 1)
        v["perdida_voz_db"]["voz"] = round(f["voz"]["mic_dbfs"] - f["voz"]["aec_dbfs"], 1)
    v["realimentacion"] = any(x["realimentacion"] for x in fases)
    v["piso_aec_dbfs"] = base["aec_dbfs"] if base else None
    ok = (not v["realimentacion"]
          and all((v[k] is None or v[k] >= RECHAZO_MIN_DB) for k in ("rechazo_musica_db", "rechazo_video_db"))
          and all(p <= PERDIDA_VOZ_MAX_DB for p in v["perdida_voz_db"].values()))
    v["cumple"] = bool(ok and fases)
    return v


# --- el equipo --------------------------------------------------------------------------------------
def _pactl(*args):
    try:
        return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def fuentes(aec="bmo_ec_source"):
    """Nombres reales: micrófono crudo, fuente con AEC y monitor de la salida (o None si falta)."""
    nombres = [l.split("\t")[1] for l in _pactl("list", "short", "sources").splitlines() if "\t" in l]
    por_defecto = _pactl("get-default-source").strip()
    sumidero = _pactl("get-default-sink").strip()
    crudo = por_defecto if por_defecto and "bmo_ec" not in por_defecto and not por_defecto.endswith(".monitor") else \
        next((n for n in nombres if "input" in n and "bmo_ec" not in n), None)
    monitor = f"{sumidero}.monitor" if f"{sumidero}.monitor" in nombres else \
        next((n for n in nombres if n.endswith(".monitor") and "bmo_ec" not in n), None)
    return {"mic": crudo, "aec": aec if aec in nombres else None, "ref": monitor}


def orion_abierto():
    r = subprocess.run(["pgrep", "-f", r"^\S*python\S* (?:-\S+ )*(?:\./)?agent\.py"], capture_output=True, text=True)
    return bool(r.stdout.split())


def preparar(aec="bmo_ec_source"):
    """Lista de comprobaciones (nombre, ok, detalle) antes de la sesión."""
    f = fuentes(aec)
    vol_mic = _pactl("get-source-volume", f["mic"] or "@DEFAULT_SOURCE@").split("/")[1:2]
    return [
        ("micrófono crudo", bool(f["mic"]), f["mic"] or "no hay"),
        (f"fuente con AEC ({aec})", bool(f["aec"]), f["aec"] or "falta: instala config/pipewire/bmo-echo-cancel.conf y reinicia pipewire"),
        ("monitor de la salida", bool(f["ref"]), f["ref"] or "no hay"),
        ("Orión cerrado", not orion_abierto(), "cierra el agente: usa estos mismos dispositivos"),
        ("volumen del micrófono", True, (vol_mic[0].strip() if vol_mic else "?")),
    ]


def capturar(nombres, segundos):
    """Captura las fuentes en paralelo con `parec` (solo a memoria) y devuelve {clave: float32}."""
    procs = {k: subprocess.Popen(["parec", f"--device={n}", "--format=s16le", f"--rate={HZ}", "--channels=1",
                                  "--latency-msec=20"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
             for k, n in nombres.items()}
    time.sleep(segundos)
    for p in procs.values():
        p.terminate()
    out = {}
    for k, p in procs.items():
        datos = p.stdout.read()
        out[k] = np.frombuffer(datos[:len(datos) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    # Todas terminan a la vez, pero la fuente con AEC despierta tarde (empieza ~1 s después): alinear por el final.
    n = min(len(v) for v in out.values())
    return {k: v[len(v) - n:] for k, v in out.items()}


def sesion(salida, aec="bmo_ec_source"):
    nombres = fuentes(aec)
    if not all(nombres.values()):
        sys.exit(f"Faltan fuentes: {nombres}. Corre --preparar.")
    if orion_abierto():
        sys.exit("Orión está abierto: ciérralo antes de la sesión.")
    fases = []
    for clave, instruccion, voz in SESION:
        input(f"\n[{clave}] {instruccion}\n   Enter cuando estés listo; se captura {SEGUNDOS} s... ")
        for i in (3, 2, 1):
            print(f"   {i}...", end="\r", flush=True)
            time.sleep(1)
        print("   GRABANDO ", flush=True)
        senales = capturar(nombres, SEGUNDOS)
        m = analizar_fase(clave, voz, {k: v[HZ // 2:] for k, v in senales.items()})   # descarta medio segundo de arranque
        fases.append(m)
        print(f"   mic {m['mic_dbfs']} dBFS · aec {m['aec_dbfs']} dBFS · rechazo {m['rechazo_db']} dB"
              f"{'  ¡REALIMENTACIÓN!' if m['realimentacion'] else ''}")
        if m["realimentacion"]:
            print("   Se detiene: baja el volumen y revisa la ruta antes de repetir.")
            break
    v = veredicto(fases)
    informe = {"fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "fuentes": nombres, "fases": fases, "veredicto": v}
    os.makedirs(os.path.dirname(salida), exist_ok=True)
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=2)
    print("\n" + json.dumps(v, ensure_ascii=False, indent=2) + f"\nGuardado en {salida}")
    return informe


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preparar", action="store_true", help="solo comprueba el equipo y muestra el guion")
    ap.add_argument("--aec", default="bmo_ec_source", help="fuente con cancelación a medir (p. ej. bmo_ecm_source)")
    ap.add_argument("--salida", default="benchmarks/results/eco_a09.json")
    a = ap.parse_args()
    if a.preparar:
        todo = True
        for nombre, ok, detalle in preparar(a.aec):
            todo &= ok
            print(f"[{'ok' if ok else 'FALTA'}] {nombre}: {detalle}")
        print("\nGuion (≈12 s por fase, 6 fases):")
        for clave, instruccion, _ in SESION:
            print(f"  - {clave}: {instruccion}")
        sys.exit(0 if todo else 1)
    sesion(a.salida, a.aec)


if __name__ == "__main__":
    main()
