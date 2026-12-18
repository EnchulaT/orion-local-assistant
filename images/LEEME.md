# Imágenes del README

Todo sale de los sprites de pixel art (32×32) de `sprites/`; los originales editables de Aseprite/LibreSprite están en `fuentes/`. Para regenerar después de cambiar un dibujo:

```sh
./venv/bin/python scripts/generar_imagenes_readme.py
```

| Archivo | Qué es | Tamaño |
|---|---|---|
| `banner.png` | Cabecera del README: el personaje, el título y la constelación de Orión | 768×192 (×4) |
| `estados.png` | Los tres estados: dormido, despierto y feliz | 336×96 (×3) |
| `demo.gif` | Ilustración animada de una conversación (no es una grabación) | 640×360 (×4) |
| `logo.png` | Logo cuadrado | 256×256 (×8) |
| `social.png` | Vista previa al compartir el enlace (GitHub → Settings → Social preview) | 1280×640 (×5) |

Pendientes, para cuando existan: `screenshot.png` (captura real del escritorio) y `dashboard.png` (el tablero o el portal del celular).

Se exportan agrandadas por un factor entero, sin suavizado, y el README las muestra a su tamaño real para que los píxeles queden nítidos.
