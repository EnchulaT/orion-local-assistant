"""Entrena la cabeza personal del wake word con TUS grabaciones y la evalúa.

Pasos (receta de benchmarks/results/wakeword_cabeza_personal.md):
  1. Etiqueta qué clips positivos traen de verdad la frase: los transcribe con Nemotron (se
     guarda en benchmarks/wakeword/etiquetas.json para no repetirlo) y filtra con REGEX_BMO.
  2. Calcula los embeddings de openWakeWord por fragmento de 80 ms (mismo código que el agente,
     audio/wakeword_head.vectores_por_fragmento), tras calentar el extractor con 2 s de ruido real.
  3. Positivos: fragmentos que terminan en [fin_de_voz − 0,15 s, fin_de_voz + 0,30 s]. Negativos:
     corpus de frases (sin «bmo»), palabras parecidas, ruido ambiente y activaciones falsas minadas
     (benchmarks/wakeword/falsas/).
  4. Validación cruzada por clip (ningún clip se evalúa con un modelo que lo vio) y, al final,
     entrena con todo y guarda models/wakeword_cabeza.npz.

    ./venv/bin/python benchmarks/entrenar_wakeword.py                 # red pequeña: evalúa (~8 min) y guarda
    ./venv/bin/python benchmarks/entrenar_wakeword.py --sin-cv --umbral 0.8   # solo entrena y guarda
    ./venv/bin/python benchmarks/entrenar_wakeword.py --cabeza lineal         # la regresión logística de antes
    ./venv/bin/python benchmarks/entrenar_wakeword.py --solo-evaluar
    ./venv/bin/python benchmarks/entrenar_wakeword.py --umbral 0.9 --frames 3
    ./venv/bin/python benchmarks/entrenar_wakeword.py --revisar       # escuchar clips dudosos (tu terminal)
    ./venv/bin/python benchmarks/entrenar_wakeword.py --revisar-activaciones  # separar las activaciones de BMO

Requiere scikit-learn (solo para entrenar; el agente no lo necesita) y el modelo de Nemotron
(para el paso 1, con LD_LIBRARY_PATH como en start_agent.sh; este script lo ajusta solo).
"""
import argparse
import datetime
import json
import os
import re
import sys
import warnings
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402

from audio.wakeword_head import (  # noqa: E402
    crear_features, guardar_cabeza, puntaje_persistente, vectores_por_fragmento,
)
from benchmarks.evaluar_wakeword import DIR_WAKE, clips, eventos, leer_wav, negativos_del_corpus  # noqa: E402

# El usuario pronuncia «bmo» como «bimo/vimo»; Whisper lo transcribe así.
REGEX_BMO = re.compile(
    r"\b(?:vimos?|bimos?|bimmo|bimbo|bimu|bim|dimo|dimu|mimo|pimo|pima|bmo|b\.? ?mo|be ?mo(?:ved|re)?|bemo|vemo"
    r"|v-?more|monk)\b", re.I)
# «Oriel» (2026-12-11): cada clip de positivos/oriel/ es la usuaria diciendo «Oriel», así que entran
# todos, sin pasar por Whisper (lo transcribía como «Orien», «¿Cuáles son?»… y descartaba la mitad).
# Para «bmo» se mantiene el filtro de siempre. None = sin filtro.
PALABRAS = {"bmo": REGEX_BMO, "oriel": None, "orion": None}
ETIQUETAS = DIR_WAKE / "etiquetas.json"
MANUAL = DIR_WAKE / "etiquetas_manual.json"   # {clave: true/false}, de --revisar; manda sobre Whisper
SALIDA = RAIZ / "models" / "wakeword_cabeza.npz"
SR = 16000
UMBRALES = (0.5, 0.7, 0.8, 0.9, 0.95)
TRAMO_AMBIENTE_S = 30
PLIEGUES = 5


# ---------- 1. etiquetado ----------
def etiquetar(positivos):
    """{clave: transcripción} de cada clip positivo; transcribe solo los que falten."""
    etiquetas = json.loads(ETIQUETAS.read_text(encoding="utf-8")) if ETIQUETAS.exists() else {}
    manual = leer_manual()  # los que ya oíste a mano no necesitan Whisper
    faltan = [(k, c) for k, c in positivos if k not in etiquetas and k not in manual]
    if faltan:
        # Con Nemotron desde el 2026-12-12 (whisper se quitó del proyecto).
        print(f"Transcribiendo {len(faltan)} clips con Nemotron...", flush=True)
        os.chdir(RAIZ)
        from audio.stt_nemotron import NemotronSTT
        from core.config import load_config
        cfg = load_config()
        stt = NemotronSTT(cfg["nemotron_dir"], idioma=cfg.get("nemotron_idioma") or None)
        for k, c in faltan:
            etiquetas[k] = stt.transcribe(str(c)) or ""
        ETIQUETAS.write_text(json.dumps(etiquetas, ensure_ascii=False, indent=1), encoding="utf-8")
    return etiquetas


# ---------- 2-3. features y etiquetas por fragmento ----------
def relleno_de_ambiente(amb):
    """2 s del tramo de ruido de volumen mediano, para calentar el extractor."""
    rms = sorted((float(np.sqrt(np.mean(amb[i:i + SR].astype(np.float32) ** 2))), i)
                 for i in range(0, len(amb) - SR, SR))
    ini = rms[len(rms) // 2][1]
    return amb[ini:ini + 2 * SR]


def tramo_de_voz(audio, minimo=0.01):
    """(inicio, fin) en segundos de la voz, por energía en ventanas de 50 ms con umbral relativo
    (los clips grabados lejos o bajito no llegan a un umbral fijo)."""
    x = audio.astype(np.float32) / 32768
    r = np.array([np.sqrt(np.mean(x[k:k + 800] ** 2)) for k in range(0, len(x) - 800, 800)])
    if not len(r):
        return 0.0, len(x) / SR
    v = np.flatnonzero(r > max(minimo, 0.25 * r.max()))
    if not len(v):
        return 0.0, 0.0
    return v[0] * 0.05, (v[-1] + 1) * 0.05


def calcular(features, relleno, audio, tramo=None):
    """X (n, 1536), t (fin de cada fragmento, s), y (0/1) y máscara de fragmentos a ignorar."""
    vectores_por_fragmento(features, relleno)
    X = vectores_por_fragmento(features, audio)
    t = (np.arange(len(X)) + 1) * 1280 / SR
    y = np.zeros(len(X), int)
    ignorar = np.zeros(len(X), bool)
    if tramo:
        ini, fin = tramo
        y[(t >= fin - 0.15) & (t <= fin + 0.30)] = 1
        # ni positivo ni negativo: la frase a medias y la cola justo después
        ignorar = ((t > ini + 0.2) & (t < fin - 0.15)) | ((t > fin + 0.30) & (t <= fin + 0.8))
    return X, t, y, ignorar


def es_valido(clave, etiquetas, manual, regex=REGEX_BMO):
    if clave in manual:
        return bool(manual[clave])
    return bool(regex.search(etiquetas.get(clave, "")))


def es_de_la_palabra(variante, palabra):
    """¿La carpeta positivos/<variante> es de esta palabra? (bmo, oye_bmo, hey_bmo → «bmo»)."""
    return palabra in variante.split("_")


def leer_manual():
    return json.loads(MANUAL.read_text(encoding="utf-8")) if MANUAL.exists() else {}


def revisar():
    """Reproduce los clips positivos que Whisper no reconoce (y aún no revisados) y guarda tu veredicto."""
    import audio  # noqa: F401,E402  (antes que sounddevice: sin cliente JACK)
    import sounddevice as sd
    etiquetas, manual = json.loads(ETIQUETAS.read_text(encoding="utf-8")), leer_manual()
    pendientes = [k for k, t in sorted(etiquetas.items()) if k not in manual and not REGEX_BMO.search(t)]
    print(f"{len(pendientes)} clips por revisar. s = sí dije la frase, n = no / no se entiende, "
          "Enter = repetir, q = salir.")
    for k in pendientes:
        audio = leer_wav(DIR_WAKE / "positivos" / k)
        while True:
            print(f"\n{k}  (Whisper oyó: «{etiquetas[k]}»)")
            sd.play(audio, SR, blocking=True)
            r = input("   ¿Se oye la frase? [s/n/Enter/q]: ").strip().lower()
            if r in ("s", "n", "q"):
                break
        if r == "q":
            break
        manual[k] = r == "s"
        MANUAL.write_text(json.dumps(manual, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Guardado en {MANUAL}.")


TECLAS_FRASE = {"b": "bmo", "h": "hey_bmo", "o": "oye_bmo"}


def destino_activacion(respuesta, nombre):
    """Carpeta (relativa a DIR_WAKE) y nombre al que se mueve una activación según tu respuesta.

    b/h/o = dijiste «bmo»/«hey bmo»/«oye bmo» (positivo); n = falsa (negativo al entrenar);
    d = dudosa (a `dudosas/`, que no se usa para entrenar). None = respuesta no válida.
    """
    if respuesta in TECLAS_FRASE:
        return Path("positivos") / TECLAS_FRASE[respuesta], f"act_{nombre}"
    if respuesta == "n":
        return Path("falsas"), nombre
    if respuesta == "d":
        return Path("dudosas"), nombre
    return None


def revisar_activaciones():
    """Reproduce cada activación guardada por el agente y la mueve según tu veredicto."""
    import shutil
    import sounddevice as sd
    carpeta = DIR_WAKE / "activaciones"
    pendientes = clips(carpeta)
    manual = leer_manual()
    print(f"{len(pendientes)} activaciones por revisar (cada clip son los 2 s que hicieron disparar a BMO).\n"
          "  b / h / o = dijiste «bmo» / «hey bmo» / «oye bmo»   n = falsa (TV, gente, teclado, ruido...)\n"
          "  d = dudosa, no la uses   Enter = repetir   + = repetir más fuerte   q = salir\n"
          "Lo que muevas ya no vuelve a salir; puedes parar cuando quieras y seguir después.")
    for i, c in enumerate(pendientes, 1):
        audio = leer_wav(c)
        x = audio.astype(np.float32) / 32768
        pico = float(np.max(np.abs(x - x.mean()))) if len(x) else 0.0
        ganancia = 1.0
        while True:
            aviso = "  ← muy baja: ¿lejana?" if pico < 0.05 else ""
            print(f"\n[{i}/{len(pendientes)}] {c.name}  pico {pico:.3f}{aviso}")
            sd.play(np.clip(x * ganancia, -1, 1), SR, blocking=True)
            r = input("   ¿Qué era? [b/h/o/n/d/Enter/+/q]: ").strip().lower()
            if r == "+":
                ganancia = min(0.5 / max(pico, 1e-4), 50.0)
                continue
            if r == "q" or destino_activacion(r, c.name):
                break
        if r == "q":
            break
        sub, nombre = destino_activacion(r, c.name)
        (DIR_WAKE / sub).mkdir(parents=True, exist_ok=True)
        shutil.move(str(c), str(DIR_WAKE / sub / nombre))
        if sub.parts[0] == "positivos":
            manual[f"{sub.name}/{nombre}"] = True  # ya lo oíste: no hace falta que Whisper lo etiquete
            MANUAL.write_text(json.dumps(manual, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"   → {sub / nombre}")
    quedan = len(clips(carpeta))
    print(f"\nQuedan {quedan} por revisar. Para reentrenar: ./venv/bin/python benchmarks/entrenar_wakeword.py")


def reunir_datos(features, palabra="bmo", solo_ambiente=False, sin_pitido=False):
    todas = sorted(d.name for d in (DIR_WAKE / "positivos").glob("*") if d.is_dir())
    variantes = [v for v in todas if es_de_la_palabra(v, palabra)]
    otras = [v for v in todas if v not in variantes]    # la otra palabra de despertar: negativos
    positivos = [(f"{v}/{c.name}", c) for v in variantes for c in clips(DIR_WAKE / "positivos" / v)]
    filtro = PALABRAS[palabra]
    etiquetas = etiquetar(positivos) if filtro is not None else {}

    ambientes = clips_ambiente(DIR_WAKE)
    if not ambientes:
        sys.exit("Falta ruido ambiente: graba con grabar_wakeword.py ambiente --segundos 600")
    audios_amb = [leer_wav(c) for c in ambientes]
    relleno = relleno_de_ambiente(audios_amb[0])

    manual = leer_manual()
    datos, descartados = [], []

    def agregar(nombre, tipo, variante, audio, tramo=None):
        X, t, y, ign = calcular(features, relleno, audio, tramo)
        datos.append(dict(nombre=nombre, tipo=tipo, variante=variante,
                          X=X[~ign], y=y[~ign], X_all=X, t_all=t))

    for k, c in positivos:
        if filtro is None or es_valido(k, etiquetas, manual, filtro):
            a = leer_wav(c)
            if sin_pitido:
                # Tandas antiguas con la cola del aviso de 880 Hz antes de la voz.
                a = a[SR // 5:]
            tramo = tramo_de_voz(a, minimo=0.007 if sin_pitido else 0.01)
            if tramo[1] > tramo[0]:
                agregar(k, "pos", k.split("/")[0], a, tramo)
            else:
                descartados.append((k, "voz por debajo del umbral"))
        else:
            descartados.append((k, etiquetas.get(k, "")))
    if not solo_ambiente:
        for c in clips(DIR_WAKE / "parecidas"):
            agregar(f"parecidas/{c.name}", "neg", "parecida", leer_wav(c))
        for v in otras:
            for c in clips(DIR_WAKE / "positivos" / v):
                agregar(f"{v}/{c.name}", "neg", "otra_palabra", leer_wav(c))
        for c in negativos_del_corpus(palabra):
            agregar(f"corpus/{c.name}", "neg", "corpus", leer_wav(c))
        for c in clips(DIR_WAKE / "falsas"):
            agregar(f"falsas/{c.name}", "neg", "falsa", leer_wav(c))
    paso = TRAMO_AMBIENTE_S * SR
    for c, a in zip(ambientes, audios_amb):
        for k in range(0, len(a) - SR, paso):
            agregar(f"{c.parent.name}/{c.stem}_{k // paso:02d}", "amb", "ambiente", a[k:k + paso])
    return datos, descartados, variantes


# ---------- 4. entrenamiento y evaluación ----------
def entrenar(datos, C, cabeza="lineal", oculta=32, alpha=3.0, iteraciones=60):
    """Escalador + cabeza. «lineal»: regresión logística (C). «mlp»: una capa oculta ReLU de `oculta`
    neuronas (alpha = regularización L2). Validación cruzada 2026-12-03 (umbral 0,8, 3 fragmentos):
    la mlp dejó pasar 5/32 activaciones falsas minadas frente a 11/32 de la lineal, igual acierto «bmo»."""
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    X = np.vstack([d["X"] for d in datos])
    y = np.concatenate([d["y"] for d in datos])
    if cabeza == "mlp":
        from sklearn.neural_network import MLPClassifier
        # MLPClassifier no acepta class_weight: se balancea repitiendo los positivos.
        rep = max(1, int((y == 0).sum() / max(1, (y == 1).sum())))
        X = np.vstack([X] + [X[y == 1]] * (rep - 1))
        y = np.concatenate([y] + [y[y == 1]] * (rep - 1))
        clf = MLPClassifier((oculta,), alpha=alpha, max_iter=iteraciones, random_state=0)
    else:
        from sklearn.linear_model import LogisticRegression
        clf = LogisticRegression(C=C, class_weight="balanced", max_iter=3000)
    return make_pipeline(StandardScaler(), clf).fit(X, y)


_CV = {}   # datos y opciones para los procesos hijos (los heredan por fork, sin copiarlos)


def _un_pliegue(f):
    """Entrena sin el pliegue `f` y devuelve {nombre: probabilidades} de los clips de ese pliegue."""
    from threadpoolctl import threadpool_limits
    datos, C, opciones, hilos = _CV["datos"], _CV["C"], _CV["opciones"], _CV["hilos"]
    print(f"Entrenando pliegue {f + 1}/{PLIEGUES}...", flush=True)
    with threadpool_limits(hilos):
        clf = entrenar([d for d in datos if d["pliegue"] != f], C, **opciones)
        return {d["nombre"]: clf.predict_proba(d["X_all"])[:, 1] for d in datos if d["pliegue"] == f}


def validacion_cruzada(datos, C, paralelo=True, **opciones):
    """{nombre: (dato, probabilidades por fragmento)} con modelos que no vieron ese clip.
    Con `paralelo`, cada pliegue en su proceso (los núcleos se reparten entre ellos)."""
    for tipo in ("pos", "neg", "amb"):
        for j, d in enumerate(d for d in datos if d["tipo"] == tipo):
            d["pliegue"] = j % PLIEGUES
    por_nombre = {d["nombre"]: d for d in datos}
    _CV.update(datos=datos, C=C, opciones=opciones, hilos=max(1, (os.cpu_count() or 1) // PLIEGUES))
    if paralelo and PLIEGUES > 1:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(PLIEGUES, mp_context=multiprocessing.get_context("fork")) as ex:
            partes = list(ex.map(_un_pliegue, range(PLIEGUES)))
    else:
        partes = [_un_pliegue(f) for f in range(PLIEGUES)]
    return {n: (por_nombre[n], p) for parte in partes for n, p in parte.items()}


def falsas_por_hora(eventos, minutos):
    """Activaciones falsas por hora; None si no hay minutos de ambiente."""
    if not minutos:
        return None
    return round(eventos * 60 / minutos, 1)


def clips_ambiente(dir_wake):
    """Ruido ambiente: los tramos cortos de ambiente/ y luego los de ambiente_largo/ (si existe)."""
    return clips(Path(dir_wake) / "ambiente") + clips(Path(dir_wake) / "ambiente_largo")


def serie_persistente(p, n):
    return [puntaje_persistente(p[max(0, i - n + 1):i + 1], n) for i in range(len(p))]


def informe(puntos, variantes, descartados, frames_lista, C, cabeza="lineal"):
    detalle = f"C={C}" if cabeza == "lineal" else "red de una capa oculta"
    lineas = [f"# Cabeza personal del wake word ({cabeza}): validación cruzada ({PLIEGUES} pliegues, {detalle})",
              "", f"Fecha: {datetime.date.today().isoformat()}", ""]
    n_var = {v: sum(1 for d, _ in puntos.values() if d["variante"] == v) for v in variantes}
    lineas.append("Clips positivos válidos: " + ", ".join(f"«{v.replace('_', ' ')}» {n}" for v, n in n_var.items())
                  + f". Descartados (Whisper no oyó la frase y no se marcaron a mano): {len(descartados)}.")
    minutos = sum(d["t_all"][-1] for d, _ in puntos.values() if d["tipo"] == "amb") / 60
    for n in frames_lista:
        lineas += ["", f"## Exigiendo {n} fragmento(s) de 80 ms seguidos sobre el umbral", "",
                   "| | " + " | ".join(f"≥{u}" for u in UMBRALES) + " |", "|---|" + "---|" * len(UMBRALES)]
        for v in variantes:
            s = np.array([puntaje_persistente(p, n) for d, p in puntos.values() if d["variante"] == v])
            if len(s):
                lineas.append(f"| acierto «{v.replace('_', ' ')}» | "
                              + " | ".join(f"{100 * np.mean(s >= u):.0f} %" for u in UMBRALES) + " |")
        for var, etiqueta in (("corpus", "falsas: tus frases normales"), ("parecida", "falsas: palabras parecidas"),
                              ("falsa", "falsas: activaciones minadas"), ("otra_palabra", "falsas: la otra palabra de despertar")):
            s = [puntaje_persistente(p, n) for d, p in puntos.values() if d["variante"] == var]
            if s:
                lineas.append(f"| {etiqueta} ({len(s)} clips) | "
                              + " | ".join(str(sum(x >= u for x in s)) for u in UMBRALES) + " |")
        ev = {u: 0 for u in UMBRALES}
        for d, p in puntos.values():
            if d["tipo"] == "amb":
                serie = list(zip(d["t_all"], serie_persistente(p, n)))
                for u in UMBRALES:
                    ev[u] += eventos(serie, u)
        lineas.append(f"| falsas en ambiente ({minutos:.1f} min), total | "
                      + " | ".join(str(ev[u]) for u in UMBRALES) + " |")
        lineas.append(f"| falsas por hora en ambiente | "
                      + " | ".join(str(falsas_por_hora(ev[u], minutos)) for u in UMBRALES) + " |")
    if descartados:
        lineas += ["", "## Clips descartados", ""] + [f"- `{k}`: «{t}»" for k, t in descartados]
    return "\n".join(lineas)


def main():
    ap = argparse.ArgumentParser(description="Entrena la cabeza personal del wake word.")
    ap.add_argument("--cabeza", choices=("mlp", "lineal"), default="mlp",
                    help="mlp = red pequeña (por defecto); lineal = regresión logística de antes")
    ap.add_argument("--C", type=float, default=0.01, help="regularización de la lineal (menor = más simple)")
    ap.add_argument("--oculta", type=int, default=32, help="neuronas de la capa oculta (mlp)")
    ap.add_argument("--alpha", type=float, default=3.0, help="regularización L2 de la mlp (mayor = más simple)")
    cv = ap.add_mutually_exclusive_group()
    cv.add_argument("--cv-despues", action="store_true",
                    help="guarda primero el modelo y evalúa los pliegues en serie para reducir el uso de RAM")
    cv.add_argument("--sin-cv", action="store_true", help="no hace la validación cruzada (la mlp tarda ~8 min)")
    ap.add_argument("--solo-ambiente", action="store_true",
                    help="usa como negativos solo el ambiente, sin otras palabras, corpus ni falsas activaciones")
    ap.add_argument("--sin-pitido", action="store_true",
                    help="omite los primeros 200 ms de positivos con pitido y admite voz de menor energía")
    ap.add_argument("--umbral", type=float, default=0.9, help="umbral que se guarda en el modelo")
    ap.add_argument("--frames", type=int, default=3, help="fragmentos seguidos exigidos")
    ap.add_argument("--solo-evaluar", action="store_true", help="no guarda el modelo")
    ap.add_argument("--informe", help="además escribe el informe en este archivo .md")
    ap.add_argument("--salida", help="Orión se guarda como models/wakeword_orion_candidato.npz")
    ap.add_argument("--palabra", choices=sorted(PALABRAS), default="bmo",
                    help="palabra de despertar: sus carpetas de positivos; las de la otra palabra son negativos")
    ap.add_argument("--revisar", action="store_true",
                    help="escucha los clips que Whisper no reconoce y marca a mano si traen la frase")
    ap.add_argument("--revisar-activaciones", action="store_true",
                    help="escucha las activaciones guardadas por BMO y sepáralas en positivos/falsas")
    args = ap.parse_args()
    if args.revisar:
        return revisar() or 0
    if args.revisar_activaciones:
        return revisar_activaciones() or 0
    warnings.filterwarnings("ignore")

    if not any(es_de_la_palabra(d.name, args.palabra) and any(d.glob("*.wav"))
               for d in (DIR_WAKE / "positivos").glob("*") if d.is_dir()):
        ap.error(f"Faltan grabaciones de {args.palabra}. Usa grabar_wakeword.py tanda --frase {args.palabra}")
    features = crear_features()
    if args.salida is None:
        nombre = {"bmo": SALIDA.name, "oriel": "wakeword_oriel.npz",
                  "orion": "wakeword_orion_candidato.npz"}[args.palabra]
        args.salida = str(SALIDA.with_name(nombre))
    if args.palabra == "orion" and not args.solo_evaluar and Path(args.salida).exists():
        ap.error("El candidato ya existe. Elegí otro nombre con --salida.")
    print("Extrayendo características de voz y ambiente...", flush=True)
    datos, descartados, variantes = reunir_datos(features, args.palabra, args.solo_ambiente, args.sin_pitido)
    print(f"Clips: {sum(d['tipo'] == 'pos' for d in datos)} positivos, {sum(d['tipo'] == 'neg' for d in datos)} "
          f"negativos, {sum(d['tipo'] == 'amb' for d in datos)} tramos de ambiente.", flush=True)
    if not any(d["tipo"] == "pos" for d in datos):
        ap.error("Ninguna grabación positiva pasó el control de nivel.")

    opciones = dict(cabeza=args.cabeza, oculta=args.oculta, alpha=args.alpha)
    def evaluar():
        print(f"Validación cruzada ({args.cabeza})...", flush=True)
        texto = informe(validacion_cruzada(datos, args.C, paralelo=not args.cv_despues, **opciones), variantes, descartados,
                        sorted({2, 3, 4, args.frames}), args.C, args.cabeza)
        print("\n" + texto)
        if args.informe:
            Path(args.informe).write_text(texto + "\n", encoding="utf-8")

    if not args.sin_cv and not args.cv_despues:
        evaluar()

    if not args.solo_evaluar:
        print(f"Entrenando modelo final ({args.cabeza})...", flush=True)
        clf = entrenar(datos, args.C, **opciones)
        escalador, modelo = clf.steps[0][1], clf.steps[1][1]
        if args.cabeza == "mlp":
            salida = dict(coef=modelo.coefs_[1], intercepto=modelo.intercepts_[1],
                          w_oculta=modelo.coefs_[0], b_oculta=modelo.intercepts_[0])
            hiper = dict(oculta=args.oculta, alpha=args.alpha)
        else:
            salida = dict(coef=modelo.coef_[0], intercepto=modelo.intercept_[0])
            hiper = dict(C=args.C)
        Path(args.salida).parent.mkdir(parents=True, exist_ok=True)
        guardar_cabeza(args.salida, escalador.mean_, escalador.scale_, **salida,
                       cabeza=args.cabeza, umbral=args.umbral, frames=args.frames, **hiper,
                       frases=[v.replace("_", " ") for v in variantes],
                       solo_ambiente=args.solo_ambiente, sin_pitido=args.sin_pitido,
                       positivos=sum(d["tipo"] == "pos" for d in datos),
                       fecha=datetime.date.today().isoformat())
        print(f"\nModelo ({args.cabeza}) guardado en {args.salida} (umbral {args.umbral}, {args.frames} fragmentos).")
    if args.cv_despues:
        evaluar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
