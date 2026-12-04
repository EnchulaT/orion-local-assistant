# EXPLORATORIO (2026-12-02): código de investigación del wake word, no es producción.
# Usaba rutas del directorio temporal de la sesión (variable S); ajústalas antes de reusarlo.
"""¿Sirve una cabeza nueva (regresión logística) sobre los embeddings de openWakeWord, entrenada con tu voz?
Validación cruzada por clip (5 pliegues): ningún clip se evalúa con un modelo que lo vio."""
import sys, json, glob, os, warnings
warnings.filterwarnings("ignore")
RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")); S = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ); os.chdir(RAIZ)
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from benchmarks.evaluar_wakeword import cargar_modelo, leer_wav, clips, negativos_del_corpus, eventos, DIR_WAKE

m = cargar_modelo(RAIZ + "/wakeword.onnx")
validos = json.load(open(f"{S}/wake_validos.json"))
amb = leer_wav(sorted(glob.glob(str(DIR_WAKE / "ambiente/*.wav")))[0])
V = 16000
rms = sorted(((float(np.sqrt(np.mean(amb[i:i+V].astype(np.float32) ** 2))), i) for i in range(0, len(amb) - V, V)))
RELLENO = amb[rms[len(rms) // 2][1]: rms[len(rms) // 2][1] + 2 * V]
RELLENO = np.concatenate([RELLENO, RELLENO])[:2 * V] if len(RELLENO) < 2 * V else RELLENO

def feats(audio, relleno=True):
    """[(segundo_fin, vector 1536)] por fragmento, tras calentar el extractor con ruido real."""
    m.reset()
    if relleno:
        for i in range(0, len(RELLENO) - 1280 + 1, 1280):
            m.predict(RELLENO[i:i + 1280])
    out = []
    for i in range(0, len(audio) - 1280 + 1, 1280):
        m.predict(audio[i:i + 1280])
        out.append(((i + 1280) / 16000, m.preprocessor.get_features(16)[0].reshape(-1).copy()))
    return out

def span(audio):
    x = audio.astype(np.float32) / 32768
    r = np.array([np.sqrt(np.mean(x[k:k + 800] ** 2)) for k in range(0, len(x) - 800, 800)])
    v = np.flatnonzero(r > 0.04)
    return (v[0] * 0.05, (v[-1] + 1) * 0.05) if len(v) else (0.0, len(x) / 16000)

datos = []   # dicts: grupo, tipo(pos/neg), variante, X, y, t
cache = f"{S}/wake_feats.npz"
def agregar(nombre, tipo, variante, audio, positivo_span=None):
    f = feats(audio)
    t = np.array([a for a, _ in f]); X = np.stack([b for _, b in f])
    y = np.zeros(len(t), int); ignorar = np.zeros(len(t), bool)
    if positivo_span:
        ini, fin = positivo_span
        y[(t >= fin - 0.15) & (t <= fin + 0.30)] = 1
        ignorar = ((t > ini + 0.2) & (t < fin - 0.15)) | ((t > fin + 0.30) & (t <= fin + 0.8))
    datos.append(dict(nombre=nombre, tipo=tipo, variante=variante, X=X[~ignorar], y=y[~ignorar], t=t[~ignorar], X_all=X, t_all=t))

for var in ("hey_bmo", "bmo", "oye_bmo"):
    for c in clips(DIR_WAKE / "positivos" / var):
        a = leer_wav(c)
        if validos[f"{var}/{c.name}"]:
            agregar(f"{var}/{c.name}", "pos", var, a, span(a))
for c in clips(DIR_WAKE / "parecidas"): agregar(f"par/{c.name}", "neg", "parecida", leer_wav(c))
for c in negativos_del_corpus(): agregar(f"corp/{c.name}", "neg", "corpus", leer_wav(c))
# ambiente: 5 tramos contiguos de 36 s (un grupo por tramo)
tramo = len(amb) // 5
for k in range(5):
    agregar(f"amb/{k}", "amb", "ambiente", amb[k * tramo:(k + 1) * tramo])
import pickle; pickle.dump(datos, open(f"{S}/wake_datos.pkl", "wb"))
print("clips:", {t: sum(d['tipo'] == t for d in datos) for t in ("pos", "neg", "amb")},
      "| ventanas positivas:", sum(int(d['y'].sum()) for d in datos))

