"""Mide y dibuja una simulación de la culebrita: python3 benchmarks/culebrita/medir.py sec.json tira.png

Imprime el salto máximo por cuadro de cualquier punto (px a 60 fps; > ~10 px se ve como teletransporte)
y guarda una tira con un cuadro cada 0,25 s.
"""
import json, math, sys
from PIL import Image, ImageDraw
cuadros = json.load(open(sys.argv[1]))
# salto: lo máximo que se mueve un punto entre dos cuadros seguidos (a 60 fps)
peor = {}
for a, b in zip(cuadros, cuadros[1:]):
    m = max(math.dist(p, q) for p, q in zip(a["p"], b["p"]))
    peor[b["e"]] = max(peor.get(b["e"], 0), m)
print("salto máximo por cuadro (px):", {k: round(v, 1) for k, v in peor.items()})
# tira: un cuadro cada 0,25 s
sel = cuadros[::15]
cols = 10; filas = (len(sel) + cols - 1) // cols
img = Image.new("RGB", (200*cols, 140*filas), (6, 20, 27)); d = ImageDraw.Draw(img)
for i, c in enumerate(sel):
    ox, oy = (i % cols)*200, (i // cols)*140
    pts = [((x-50)*200/250+ox, (y-30)*140/170+oy) for x, y in c["p"]]
    d.line(pts, fill=(110, 200, 210), width=8, joint="curve")
    d.ellipse([pts[0][0]-4, pts[0][1]-4, pts[0][0]+4, pts[0][1]+4], fill="white")
    d.text((ox+4, oy+4), f'{c["e"]} {i*0.25:.2f}s', fill="white")
img.save(sys.argv[2])
