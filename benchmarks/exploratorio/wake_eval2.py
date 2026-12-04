# EXPLORATORIO (2026-12-02): código de investigación del wake word, no es producción.
# Usaba rutas del directorio temporal de la sesión (variable S); ajústalas antes de reusarlo.
import sys, os, pickle, warnings
warnings.filterwarnings("ignore")
RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")); S = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from benchmarks.evaluar_wakeword import eventos
datos = pickle.load(open(f"{S}/wake_datos.pkl", "rb"))
K = 5
for tipo in ("pos", "neg", "amb"):
    for j, d in enumerate([d for d in datos if d["tipo"] == tipo]): d["fold"] = j % K

def persistente(p, n):
    """Puntaje exigiendo n fragmentos seguidos: máximo de la ventana móvil de mínimos."""
    p = np.asarray(p)
    if n <= 1 or len(p) < n: return float(p.max()) if len(p) else 0.0
    return float(np.max(np.min(np.stack([p[i:len(p) - n + 1 + i] for i in range(n)]), axis=0)))

C = float(sys.argv[1]) if len(sys.argv) > 1 else 0.01
puntos = {}   # (tipo,variante,nombre) -> p por ventana
for f in range(K):
    tr = [d for d in datos if d["fold"] != f]; te = [d for d in datos if d["fold"] == f]
    clf = make_pipeline(StandardScaler(), LogisticRegression(C=C, class_weight="balanced", max_iter=3000)).fit(
        np.vstack([d["X"] for d in tr]), np.concatenate([d["y"] for d in tr]))
    for d in te: puntos[d["nombre"]] = (d, clf.predict_proba(d["X_all"])[:, 1])

U = [0.5, 0.7, 0.8, 0.9, 0.95]
for n in (1, 2, 3, 4):
    print(f"\n=== exigir {n} fragmento(s) seguido(s) por encima del umbral (C={C}) ===")
    print("umbral                    " + "  ".join(f"{u:>5}" for u in U))
    for var in ("hey_bmo", "bmo", "oye_bmo"):
        s = [persistente(p, n) for d, p in puntos.values() if d["variante"] == var]
        print(f"recall {var:9}          " + "  ".join(f"{100*np.mean(np.array(s) >= u):4.0f}%" for u in U))
    for var, etiqueta in (("corpus", "falsos: tu habla normal (49)"), ("parecida", "falsos: palabras parecidas (16)")):
        s = [persistente(p, n) for d, p in puntos.values() if d["variante"] == var]
        print(f"{etiqueta:26}" + "  ".join(f"{sum(1 for x in s if x >= u):>5}" for u in U))
    ev = {u: 0 for u in U}; mins = 0.0
    for d, p in puntos.values():
        if d["tipo"] != "amb": continue
        mins += d["t_all"][-1] / 60
        pn = np.array([persistente(p[max(0, i - n + 1):i + 1], n) if i >= n - 1 else 0.0 for i in range(len(p))])
        for u in U: ev[u] += eventos(list(zip(d["t_all"], pn)), u)
    print(f"{'falsas/min en ambiente':26}" + "  ".join(f"{ev[u]/mins:5.2f}" for u in U) + f"   ({mins:.1f} min)")

# ¿cuáles clips ajenos activan con n=3, umbral 0.9?
print("\nclips de voz ajena que activan con 3 seguidos a 0.9:")
for nombre, (d, p) in puntos.items():
    if d["tipo"] == "neg" and persistente(p, 3) >= 0.9: print("  ", nombre)
