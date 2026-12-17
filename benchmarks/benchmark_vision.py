#!/usr/bin/env python3
"""J16: OCR (tesseract spa+eng) contra un modelo visual local (LFM3-VL-2B + proyector, llama-server --mmproj) con
imágenes SINTÉTICAS de interfaces, documentos y mensajes de error en español (nada de pantallas reales). Mide
acierto por pregunta (la respuesta debe contener las palabras esperadas), latencia y RAM. El nivel «accesibilidad»
(título de la ventana activa por hyprctl) no lee contenido: solo se anota si el título bastaría para responder.

    ./venv/bin/python benchmarks/benchmark_vision.py [--salida resultados.json]
"""
import argparse
import base64
import io
import json
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
SERVIDOR = RAIZ / "llama.cpp" / "build" / "bin" / "llama-server"
MODELO = RAIZ / "models/llm/vision/LFM3-VL-2B-Q4_K_M.gguf"
PROYECTOR = RAIZ / "models/llm/vision/mmproj-LFM3-VL-2B-Q8_0.gguf"
SANS, MONO = "/usr/share/fonts/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/liberation/LiberationMono-Regular.ttf"
NEGRITA = "/usr/share/fonts/liberation/LiberationSans-Bold.ttf"


def f(t, n):
    return ImageFont.truetype(t, n)


def dialogo_error():
    im = Image.new("RGB", (900, 420), "#e8e8e8"); d = ImageDraw.Draw(im)
    d.rectangle((60, 50, 840, 370), fill="white", outline="#888", width=2)
    d.rectangle((60, 50, 840, 100), fill="#b00020")
    d.text((80, 62), "Error de conexión", fill="white", font=f(NEGRITA, 26))
    d.text((90, 140), "No se pudo conectar con el servidor.", fill="black", font=f(SANS, 26))
    d.text((90, 185), "Código de error: 0x80070057", fill="black", font=f(SANS, 26))
    d.text((90, 230), "Verifique su conexión a internet e intente de nuevo.", fill="black", font=f(SANS, 22))
    for x, t in ((480, "Reintentar"), (660, "Cancelar")):
        d.rectangle((x, 300, x + 150, 345), fill="#1a73e8" if t == "Reintentar" else "#ddd", outline="#555")
        d.text((x + 22, 311), t, fill="white" if t == "Reintentar" else "black", font=f(SANS, 22))
    return im


def factura():
    im = Image.new("RGB", (800, 900), "white"); d = ImageDraw.Draw(im)
    d.text((50, 40), "Librería El Faro S.A.S.", fill="black", font=f(NEGRITA, 34))
    d.text((50, 95), "Factura No. 004-1587    Fecha: 14/03/2026", fill="black", font=f(SANS, 24))
    filas = [("Cuaderno argollado", "2", "18.500"), ("Lapicero negro", "10", "2.200"), ("Resaltador amarillo", "3", "4.900")]
    d.text((50, 190), "Descripción", fill="black", font=f(NEGRITA, 24)); d.text((450, 190), "Cant.", fill="black", font=f(NEGRITA, 24)); d.text((600, 190), "Valor", fill="black", font=f(NEGRITA, 24))
    for k, (a, b, c) in enumerate(filas):
        y = 240 + 50 * k
        d.text((50, y), a, fill="black", font=f(SANS, 24)); d.text((470, y), b, fill="black", font=f(SANS, 24)); d.text((600, y), c, fill="black", font=f(SANS, 24))
    d.line((50, 410, 750, 410), fill="black", width=2)
    d.text((420, 430), "Total a pagar: $ 74.500", fill="black", font=f(NEGRITA, 30))
    return im


def interfaz():
    im = Image.new("RGB", (1000, 600), "#f4f4f4"); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1000, 44), fill="#2b2b2b"); d.text((20, 8), "Configuración — Sonido", fill="white", font=f(SANS, 24))
    d.rectangle((0, 44, 220, 600), fill="#e0e0e0")
    for k, t in enumerate(["General", "Sonido", "Pantalla", "Red", "Privacidad"]):
        d.text((24, 70 + 56 * k), t, fill="#0b57d0" if t == "Sonido" else "black", font=f(NEGRITA if t == "Sonido" else SANS, 24))
    d.text((260, 80), "Volumen general", fill="black", font=f(SANS, 26)); d.rectangle((260, 130, 900, 142), fill="#bbb"); d.rectangle((260, 130, 640, 142), fill="#0b57d0"); d.text((920, 118), "60", fill="black", font=f(SANS, 24))
    d.text((260, 200), "Modo silencio", fill="black", font=f(SANS, 26)); d.rounded_rectangle((520, 200, 600, 236), 18, fill="#bbb")
    d.ellipse((524, 204, 556, 232), fill="white")
    d.text((260, 280), "Salida de audio", fill="black", font=f(SANS, 26)); d.rectangle((520, 276, 900, 320), fill="white", outline="#555"); d.text((532, 284), "Auriculares Bluetooth", fill="black", font=f(SANS, 24))
    d.rectangle((700, 520, 850, 565), fill="#0b57d0"); d.text((730, 530), "Aplicar", fill="white", font=f(SANS, 24))
    return im


def terminal():
    im = Image.new("RGB", (1000, 360), "#1e1e1e"); d = ImageDraw.Draw(im)
    for k, (t, c) in enumerate([("$ python entrenar.py --epocas 50", "#9cdcfe"), ("Cargando datos…", "#ddd"),
                                ("Traceback (most recent call last):", "#f48771"), ('  File "entrenar.py", line 42, in <module>', "#ddd"),
                                ("FileNotFoundError: [Errno 2] No such file or directory: 'datos/corpus.csv'", "#f48771")]):
        d.text((20, 20 + 52 * k), t, fill=c, font=f(MONO, 22))
    return im


def formas():
    im = Image.new("RGB", (700, 400), "white"); d = ImageDraw.Draw(im)
    for x, y in ((100, 100), (250, 180), (420, 90)):
        d.ellipse((x, y, x + 90, y + 90), fill="red")
    for x, y in ((140, 280), (520, 250)):
        d.rectangle((x, y, x + 100, y + 80), fill="blue")
    return im


def grafico():
    im = Image.new("RGB", (800, 480), "white"); d = ImageDraw.Draw(im)
    d.text((220, 20), "Ventas por mes (millones de pesos)", fill="black", font=f(NEGRITA, 26))
    for k, (m, v, c) in enumerate([("Enero", 2, "#4285f4"), ("Febrero", 5, "#ea4335"), ("Marzo", 3, "#34a853")]):
        x = 140 + 190 * k
        d.rectangle((x, 420 - v * 60, x + 110, 420), fill=c)
        d.text((x + 20, 430), m, fill="black", font=f(SANS, 22)); d.text((x + 40, 385 - v * 60), str(v), fill="black", font=f(SANS, 22))
    d.line((100, 420, 760, 420), fill="black", width=2)
    return im


# (nombre, imagen, pregunta, palabras que la respuesta debe contener TODAS, ¿el texto de la imagen basta para responder?)
CASOS = [
    ("error: código", dialogo_error, "¿Cuál es el código del error que muestra la ventana?", ["0x80070057"], True),
    ("error: botones", dialogo_error, "¿Qué botones tiene la ventana?", ["reintentar", "cancelar"], True),
    ("factura: total", factura, "¿Cuánto es el total a pagar?", ["74.500"], True),
    ("factura: fecha", factura, "¿Cuál es la fecha de la factura?", ["14/03/2026"], True),
    ("interfaz: sección", interfaz, "¿Qué sección de configuración está abierta?", ["sonido"], True),
    ("interfaz: volumen", interfaz, "¿En cuánto está el volumen general?", ["60"], True),
    ("interfaz: silencio", interfaz, "¿El modo silencio está activado o desactivado?", ["desactivado"], False),
    ("terminal: causa", terminal, "¿Por qué falló el programa?", ["corpus.csv"], True),
    ("formas: círculos", formas, "¿Cuántos círculos rojos hay en la imagen? Responde con un número.", ["3"], False),
    ("gráfico: mayor", grafico, "¿En qué mes fueron mayores las ventas?", ["febrero"], False),
]


def png(im):
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def ocr(datos):
    t0 = time.perf_counter()
    p = subprocess.run(["tesseract", "stdin", "stdout", "-l", "spa+eng"], input=datos, capture_output=True, timeout=60)
    return p.stdout.decode("utf-8", "replace"), 1000 * (time.perf_counter() - t0)


def plano(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def acierta(texto, palabras):
    p = plano(texto).replace(" ", "")
    return all(plano(w).replace(" ", "") in p for w in palabras)


class Visual:
    def __init__(self, hilos=8):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); self.puerto = s.getsockname()[1]
        t0 = time.perf_counter()
        self.p = subprocess.Popen([str(SERVIDOR), "-m", str(MODELO), "--mmproj", str(PROYECTOR), "--host", "127.0.0.1",
                                   "--port", str(self.puerto), "-c", "4096", "-ngl", "0", "-t", str(hilos), "--no-webui", "--jinja"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(900):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.puerto}/health", timeout=1).read(); break
            except Exception:
                if self.p.poll() is not None:
                    raise RuntimeError("llama-server visual no arrancó")
                time.sleep(0.2)
        self.arranque_s = time.perf_counter() - t0

    def preguntar(self, datos, pregunta, pensar=False):
        cuerpo = {"messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(datos).decode()}},
            {"type": "text", "text": pregunta + " Responde en español, breve."}]}], "max_tokens": 900 if pensar else 160, "temperature": 0,
                  "chat_template_kwargs": {"enable_thinking": bool(pensar)}}
        t0 = time.perf_counter()
        r = urllib.request.Request(f"http://127.0.0.1:{self.puerto}/v1/chat/completions", data=json.dumps(cuerpo).encode(),
                                   headers={"Content-Type": "application/json"}, method="POST")
        d = json.load(urllib.request.urlopen(r, timeout=300))
        return d["choices"][0]["message"]["content"], 1000 * (time.perf_counter() - t0)

    def rss_mib(self):
        for l in Path(f"/proc/{self.p.pid}/status").read_text().splitlines():
            if l.startswith("VmRSS:"):
                return int(l.split()[1]) / 1024

    def cerrar(self):
        self.p.terminate()
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--salida")
    a = ap.parse_args()
    imagenes = {}
    for nombre, fn, *_ in CASOS:
        imagenes.setdefault(fn, png(fn()))
    filas, ocr_ms = [], []
    for nombre, fn, preg, esperado, _ in CASOS:
        texto, ms = ocr(imagenes[fn]); ocr_ms.append(ms)
        filas.append({"caso": nombre, "ocr_ok": acierta(texto, esperado)})
    v = Visual()
    try:
        lat, lat_p = [], []
        for fila, (nombre, fn, preg, esperado, _) in zip(filas, CASOS):
            resp, ms = v.preguntar(imagenes[fn], preg); lat.append(ms)
            resp_p, ms_p = v.preguntar(imagenes[fn], preg, pensar=True); lat_p.append(ms_p)
            fila.update(vlm_ok=acierta(resp, esperado), vlm_ms=ms, respuesta=resp.strip()[:160],
                        vlm_pensando_ok=acierta(resp_p, esperado), vlm_pensando_ms=ms_p)
        ram, arranque = v.rss_mib(), v.arranque_s
    finally:
        v.cerrar()
    n = len(CASOS)
    print(f"{n} preguntas sobre imágenes sintéticas en español\n")
    print("| caso | OCR | modelo visual | ms | con razonamiento | ms | respuesta del modelo |\n|---|---|---|---|---|---|---|")
    for fl in filas:
        print(f"| {fl['caso']} | {'✔' if fl['ocr_ok'] else '✘'} | {'✔' if fl['vlm_ok'] else '✘'} | {fl['vlm_ms']:.0f} | "
              f"{'✔' if fl['vlm_pensando_ok'] else '✘'} | {fl['vlm_pensando_ms']:.0f} | {fl['respuesta']} |")
    res = {"preguntas": n, "ocr_aciertos": sum(f_["ocr_ok"] for f_ in filas), "vlm_aciertos": sum(f_["vlm_ok"] for f_ in filas),
           "vlm_pensando_aciertos": sum(f_["vlm_pensando_ok"] for f_ in filas), "vlm_pensando_ms_mediana": statistics.median(lat_p),
           "ocr_ms_mediana": statistics.median(ocr_ms), "vlm_ms_mediana": statistics.median(lat), "vlm_ram_mib": ram, "vlm_arranque_s": arranque,
           "filas": filas}
    print(f"\nOCR {res['ocr_aciertos']}/{n} · modelo visual {res['vlm_aciertos']}/{n} · OCR {res['ocr_ms_mediana']:.0f} ms · "
          f"VLM sin razonar {res['vlm_aciertos']}/{n} ({res['vlm_ms_mediana']:.0f} ms), razonando {res['vlm_pensando_aciertos']}/{n} ({res['vlm_pensando_ms_mediana']:.0f} ms) (mediana) · RAM VLM {ram:.0f} MiB · arranque {arranque:.1f} s")
    if a.salida:
        Path(a.salida).write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
