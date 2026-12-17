"""F01: matriz de confusión del clasificador de intenciones (`core/comprension.clasificar`) sobre
`benchmarks/corpus/intenciones.json`. No ejecuta herramientas ni efectos: solo lee texto."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.comprension import CLASES, clasificar  # noqa: E402

CORPUS = Path(__file__).parent / "corpus" / "intenciones.json"


def evaluar(casos=None, clasificador=clasificar):
    casos = casos if casos is not None else json.loads(CORPUS.read_text(encoding="utf-8"))["casos"]
    matriz = {a: {b: 0 for b in CLASES} for a in CLASES}
    confusiones = []
    for c in casos:
        pred = clasificador(c["texto"])[0]
        matriz[c["clase"]][pred] += 1
        if pred != c["clase"]:
            confusiones.append({"id": c["id"], "texto": c["texto"], "esperada": c["clase"], "predicha": pred,
                                "limitrofe": c.get("limitrofe", False)})
    por_clase = {}
    for k in CLASES:
        total = sum(matriz[k].values())
        pred_k = sum(matriz[a][k] for a in CLASES)
        acierto = matriz[k][k]
        por_clase[k] = {"casos": total, "recall": round(acierto / total, 3) if total else None,
                        "precision": round(acierto / pred_k, 3) if pred_k else None}
    n = sum(sum(f.values()) for f in matriz.values())
    return {"casos": n, "exactitud": round(sum(matriz[k][k] for k in CLASES) / n, 3) if n else None,
            "matriz": matriz, "por_clase": por_clase, "confusiones": confusiones}


if __name__ == "__main__":
    r = evaluar()
    print(f"Exactitud {r['exactitud']:.1%} en {r['casos']} casos")
    print("real \\ predicha: " + " ".join(f"{k[:6]:>7}" for k in CLASES))
    for a in CLASES:
        print(f"{a:>16}: " + " ".join(f"{r['matriz'][a][b]:>7}" for b in CLASES))
    for c in r["confusiones"]:
        print(f"  {c['id']} «{c['texto']}»: esperada {c['esperada']}, predicha {c['predicha']}"
              + (" (limítrofe)" if c["limitrofe"] else ""))
