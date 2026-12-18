"""Genera las imágenes del README a partir de los sprites de images/sprites/ (32×32, pixel art).

    ./venv/bin/python scripts/generar_imagenes_readme.py

Salida en images/: logo.png, banner.png, estados.png, social.png y demo.gif. Todo se dibuja en baja resolución
y se agranda por un factor entero con vecino más cercano, para que los píxeles queden nítidos.
"""
from pathlib import Path
import random

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parents[1]
IMAGENES = RAIZ / "images"
SPRITES = IMAGENES / "sprites"

CIELO_ARRIBA = (8, 11, 32)
CIELO_ABAJO = (26, 22, 64)
ESTRELLA = (235, 240, 255)
BETELGEUSE = (255, 150, 90)
RIGEL = (150, 200, 255)
LINEA = (70, 80, 140)
TITULO = (255, 255, 255)
SOMBRA = (60, 50, 120)
TEXTO_SUAVE = (170, 180, 230)

# Tipografía de píxeles 5×7: cada glifo son 7 filas de 5 columnas («#» = píxel encendido).
GLIFOS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "%": ["##..#", "##..#", "...#.", "..#..", ".#...", "#..##", "#..##"],
    "¿": ["..#..", ".....", "..#..", "...#.", "....#", "#...#", ".###."],
    "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    "¡": ["..#..", ".....", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    ",": [".....", ".....", ".....", ".....", ".....", "..#..", ".#..."],
    ":": [".....", "..#..", ".....", ".....", ".....", "..#..", "....."],
    "-": [".....", ".....", ".....", ".###.", ".....", ".....", "....."],
    " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."],
}
# Las vocales con tilde son la letra con una marca encima (fila extra)
TILDES = {"Á": "A", "É": "E", "Í": "I", "Ó": "O", "Ú": "U", "Ñ": "N"}


def ancho_texto(texto, escala=1):
    return (len(texto) * 6 - 1) * escala


def texto(draw, x, y, cadena, color, escala=1):
    """Dibuja `cadena` en mayúsculas con la tipografía 5×7; la tilde ocupa 2 filas sobre la letra."""
    for i, ch in enumerate(cadena.upper()):
        base = TILDES.get(ch, ch)
        filas = GLIFOS.get(base, GLIFOS["?"])
        ox = x + i * 6 * escala
        for fy, fila in enumerate(filas):
            for fx, c in enumerate(fila):
                if c == "#":
                    draw.rectangle([ox + fx * escala, y + fy * escala,
                                    ox + (fx + 1) * escala - 1, y + (fy + 1) * escala - 1], fill=color)
        if ch in TILDES:
            marca = [(2, -2), (3, -3)] if ch != "Ñ" else [(1, -2), (2, -3), (3, -2), (4, -3)]
            for fx, fy in marca:
                draw.rectangle([ox + fx * escala, y + fy * escala,
                                ox + (fx + 1) * escala - 1, y + (fy + 1) * escala - 1], fill=color)


def cielo(ancho, alto, semilla=7, estrellas=60, libres=(), bandas=None):
    """Degradado en bandas (como en pixel art) con estrellas fijas."""
    img = Image.new("RGBA", (ancho, alto))
    d = ImageDraw.Draw(img)
    bandas = bandas or max(6, alto // 6)          # el GIF usa pocas: su paleta no aguanta un degradado
    for b in range(bandas):
        t = b / (bandas - 1)
        color = tuple(round(CIELO_ARRIBA[k] + (CIELO_ABAJO[k] - CIELO_ARRIBA[k]) * t) for k in range(3))
        d.rectangle([0, b * alto // bandas, ancho, (b + 1) * alto // bandas], fill=color)
    rnd = random.Random(semilla)
    for _ in range(estrellas):
        x, y = rnd.randrange(ancho), rnd.randrange(alto)
        if any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in libres):
            continue                                       # sin estrellas detrás del texto
        brillo = rnd.choice([90, 130, 180])
        d.point((x, y), fill=(brillo, brillo, min(255, brillo + 40)))
    return img


def constelacion(draw, ox, oy, w, h):
    """Orión: Betelgeuse, Bellatrix, el cinturón, Saiph y Rigel, unidos con líneas tenues."""
    pos = {"betelgeuse": (0.18, 0.12), "bellatrix": (0.80, 0.18), "alnitak": (0.40, 0.50),
           "alnilam": (0.50, 0.47), "mintaka": (0.60, 0.44), "saiph": (0.26, 0.88), "rigel": (0.84, 0.84)}
    p = {k: (ox + round(x * w), oy + round(y * h)) for k, (x, y) in pos.items()}
    for a, b in [("betelgeuse", "alnitak"), ("bellatrix", "mintaka"), ("alnitak", "alnilam"),
                 ("alnilam", "mintaka"), ("alnitak", "saiph"), ("mintaka", "rigel"), ("betelgeuse", "bellatrix")]:
        draw.line([p[a], p[b]], fill=LINEA)
    for k, (x, y) in p.items():
        color = BETELGEUSE if k == "betelgeuse" else RIGEL if k == "rigel" else ESTRELLA
        draw.point((x, y), fill=color)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            draw.point((x + dx, y + dy), fill=color if k in ("betelgeuse", "rigel") else (160, 170, 220))


def agrandar(img, factor):
    return img.resize((img.width * factor, img.height * factor), Image.NEAREST)


def sprite(nombre):
    return Image.open(SPRITES / f"orion-{nombre}.png").convert("RGBA")


def logo():
    agrandar(sprite("despierto"), 8).save(IMAGENES / "logo.png")


def banner():
    w, h = 192, 48
    img = cielo(w, h, semilla=3, estrellas=70, libres=[(8, 4, 128, 42)])
    d = ImageDraw.Draw(img)
    constelacion(d, 140, 4, 44, 40)
    img.alpha_composite(sprite("despierto"), (10, 8))
    x = 52
    texto(d, x + 1, 11, "ORIÓN", SOMBRA, escala=2)              # sombra desplazada un píxel
    texto(d, x, 10, "ORIÓN", TITULO, escala=2)
    texto(d, x, 31, "100% LOCAL", TEXTO_SUAVE)
    agrandar(img, 4).save(IMAGENES / "banner.png")      # 768 px: se muestra a tamaño real


def social():
    """Vista previa social de GitHub (1280×640): se sube a mano en Settings → Social preview."""
    w, h = 256, 128
    img = cielo(w, h, semilla=5, estrellas=110, libres=[(20, 30, 180, 100)])
    d = ImageDraw.Draw(img)
    constelacion(d, 180, 14, 64, 100)
    img.alpha_composite(agrandar(sprite("despierto"), 2), (22, 32))
    texto(d, 91, 41, "ORIÓN", SOMBRA, escala=3)
    texto(d, 90, 40, "ORIÓN", TITULO, escala=3)
    texto(d, 90, 72, "ASISTENTE DE VOZ", TEXTO_SUAVE)
    texto(d, 90, 82, "100% LOCAL", TEXTO_SUAVE)
    agrandar(img, 5).save(IMAGENES / "social.png")


def estados():
    sep = 8
    img = Image.new("RGBA", (32 * 3 + sep * 2, 32), (0, 0, 0, 0))
    for i, nombre in enumerate(("dormido", "despierto", "feliz")):
        img.alpha_composite(sprite(nombre), (i * (32 + sep), 0))
    agrandar(img, 3).save(IMAGENES / "estados.png")     # 336 px


def globo(d, x, y_base, cadena, cola_x, fondo=(255, 255, 255), cola=True, max_x=156):
    """Globo de diálogo con borde negro; «|» parte líneas. `y_base` es el borde de abajo."""
    lineas = cadena.split("|")
    w = max(ancho_texto(l) for l in lineas) + 8
    h = len(lineas) * 10 + 4
    x = max(4, min(x, max_x - w))
    y = y_base - h
    d.rectangle([x, y, x + w, y + h], fill=fondo, outline=(0, 0, 0))
    if cola:
        d.polygon([(cola_x, y + h), (cola_x + 6, y + h), (cola_x + 1, y + h + 5)], fill=fondo, outline=(0, 0, 0))
        d.line([(cola_x + 1, y + h), (cola_x + 5, y + h)], fill=fondo)
    for i, l in enumerate(lineas):
        texto(d, x + 4, y + 4 + i * 10, l, (0, 0, 0))


def cuadro(personaje, usuario=None, orion=None, zz=0):
    """Un cuadro de 160×90: el cielo, el personaje abajo y los globos de diálogo."""
    img = cielo(160, 90, semilla=11, estrellas=50, bandas=3)
    d = ImageDraw.Draw(img)
    constelacion(d, 118, 6, 34, 30)
    px, py = 20, 52
    img.alpha_composite(sprite(personaje), (px, py))
    if zz:
        for i in range(zz):
            texto(d, px + 30 + i * 7, py - 6 - i * 6, "Z", TEXTO_SUAVE)
    if usuario:                                        # lo que dice la persona: arriba a la derecha, amarillo
        globo(d, 999, 26, usuario, 0, fondo=(255, 220, 120), cola=False)
    if orion:                                          # lo que responde Orión: sobre el personaje
        globo(d, px + 2, py - 6, orion, px + 12)
    return agrandar(img, 4)                            # 640×360


def demo():
    escenas = [  # (personaje, lo que dice la persona, lo que dice Orión, zZ, décimas de segundo)
        ("dormido", None, None, 1, 6), ("dormido", None, None, 2, 6), ("dormido", None, None, 3, 6),
        ("dormido", "¡ORIÓN!", None, 0, 8),
        ("despierto", "¡ORIÓN!", None, 0, 8),
        ("despierto", "¿QUÉ TENGO|MAÑANA?", None, 0, 18),
        ("despierto", "¿QUÉ TENGO|MAÑANA?", "...", 0, 8),
        ("feliz", None, "MAÑANA A LAS 3:|LLAMAR AL BANCO", 0, 26),
        ("feliz", "GRACIAS", "¡CON GUSTO!", 0, 18),
        ("dormido", None, None, 1, 6), ("dormido", None, None, 2, 10),
    ]
    cuadros = [cuadro(p, u, o, z) for p, u, o, z, _ in escenas]
    duraciones = [t * 100 for *_, t in escenas]
    cuadros[0].save(IMAGENES / "demo.gif", save_all=True, append_images=cuadros[1:],
                    duration=duraciones, loop=0, disposal=2, optimize=True)


if __name__ == "__main__":
    logo()
    banner()
    estados()
    social()
    demo()
    for f in ("logo.png", "banner.png", "estados.png", "social.png", "demo.gif"):
        p = IMAGENES / f
        print(f"{p.relative_to(RAIZ)}  {Image.open(p).size}  {p.stat().st_size // 1024} KB")
