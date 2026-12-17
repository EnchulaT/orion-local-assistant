import io
import json
import shutil
import subprocess

import pytest
from PIL import Image, ImageDraw, ImageFont

from core import captura, pantalla

CFG = {"captura_permitida": True}


def png_con(texto, tam=(900, 300)):
    img = Image.new("RGB", tam, "white")
    d = ImageDraw.Draw(img)
    try:
        fuente = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSans.ttf", 28)
    except OSError:
        fuente = ImageFont.load_default(28)
    d.multiline_text((20, 20), texto, fill="black", font=fuente, spacing=12)
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def hypr(clase="firefox", titulo="Orión — Documentación"):
    return lambda *a: json.dumps({"class": clase, "title": titulo})


def test_j15_texto_accesible_de_la_ventana_activa():
    assert pantalla.accesible(hypr()) == "firefox — Orión — Documentación"
    assert pantalla.accesible(lambda *a: "") == "" and pantalla.accesible(lambda *a: "{}") == "" and pantalla.accesible(lambda *a: "no json") == ""


def test_j15_sin_permiso_de_captura_se_queda_en_lo_accesible_y_no_pide_vision():
    l = pantalla.leer({}, leer_hypr=hypr())
    assert (l.fuente, l.necesita_vision) == ("accesible", False) and "firefox" in l.texto and "sin permiso" in l.detalle


@pytest.mark.skipif(not shutil.which("tesseract"), reason="falta tesseract")
def test_j15_ocr_local_lee_una_pantalla_sintetica_y_evita_cargar_vision():
    png = png_con("Error: no se pudo conectar con el servidor\nRevisa tu conexion a internet e intenta\nde nuevo en unos minutos por favor")
    l = pantalla.leer(CFG, leer_hypr=hypr(), capturar=lambda c: png)
    assert l.fuente == "ocr" and not l.necesita_vision
    assert "servidor" in l.texto.lower() and "internet" in l.texto.lower()


@pytest.mark.skipif(not shutil.which("tesseract"), reason="falta tesseract")
def test_j15_pantalla_casi_vacia_o_sin_texto_si_necesita_vision():
    l = pantalla.leer(CFG, leer_hypr=hypr(), capturar=lambda c: png_con("ok"))
    assert l.fuente == "vision" and l.necesita_vision
    vacia = io.BytesIO()
    Image.new("RGB", (400, 200), "white").save(vacia, "PNG")
    assert pantalla.leer(CFG, leer_hypr=hypr(), capturar=lambda c: vacia.getvalue()).necesita_vision


def test_j15_pregunta_visual_pasa_directo_a_vision_sin_capturar_ni_ocr():
    llamadas = []
    l = pantalla.leer(CFG, pregunta_visual=True, leer_hypr=hypr(), capturar=lambda c: llamadas.append(1))
    assert l.necesita_vision and llamadas == []


def test_j15_util_descarta_ruido_y_textos_cortos():
    assert not pantalla.util("a b c")
    assert not pantalla.util("|| -- == ## @@ $$ %% ^^ && ** (( )) __ ++ ~~")
    assert pantalla.util("esto es una frase normal con bastantes palabras para el ocr")


def test_j15_fallos_de_captura_o_ocr_no_rompen():
    def falla(c):
        raise captura.CapturaFallo("grim no devolvió una imagen")
    l = pantalla.leer(CFG, leer_hypr=hypr(), capturar=falla)
    assert l.fuente == "accesible" and not l.necesita_vision and "no pude capturar" in l.detalle
    assert pantalla.ocr(b"x", ejecutar=lambda *a, **k: (_ for _ in ()).throw(OSError())) == ""
    assert pantalla.ocr(b"x", ejecutar=lambda *a, **k: subprocess.CompletedProcess(a, 1, b"", b"")) == ""
