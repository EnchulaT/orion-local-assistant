# J16 — OCR contra LFM3-VL-2B local (2026-12-17)

`benchmarks/benchmark_vision.py`: 10 preguntas sobre 6 imágenes sintéticas (diálogo de error, factura, panel de configuración, terminal con traza, formas de colores y gráfico de barras), todo en español, dibujadas con PIL (nada de pantallas reales). Se compara tesseract `spa+eng` (el OCR de `core/pantalla.py`) con LFM3-VL-2B Q4_K_M + proyector Q8_0 en `llama-server --mmproj` (CPU, 8 hilos). Acierto = la respuesta contiene las palabras esperadas.

| caso | OCR | VLM sin razonar | ms | VLM razonando | ms |
|---|---|---|---|---|---|
| error: código | ✔ | ✔ | 5390 | ✔ | 6876 |
| error: botones | ✘ | ✔ | 4493 | ✔ | 14336 |
| factura: total | ✔ | ✔ | 6586 | ✔ | 3234 |
| factura: fecha | ✔ | ✔ | 6279 | ✔ | 4447 |
| interfaz: sección abierta | ✔ | ✔ | 4969 | ✔ | 4549 |
| interfaz: volumen | ✔ | ✔ | 4700 | ✔ | 3092 |
| interfaz: interruptor activado/desactivado | ✘ | ✔ | 4478 | ✔ | 3346 |
| terminal: por qué falló | ✔ | ✔ | 3486 | ✔ | 11224 |
| formas: cuántos círculos rojos | ✘ | ✘ («Tres», cuenta bien; mi criterio exigía el dígito) | 2477 | ✔ | 4021 |
| gráfico: mes mayor | ✔* | ✔ | 2890 | ✔ | 2755 |

OCR 7/10 · modelo visual 9/10 sin razonar (en realidad 10/10 contando «Tres») · 10/10 razonando. Latencia mediana: OCR 0,84 s; VLM 4,6 s (2,5–6,6 s), razonando 4,2 s (hasta 14 s). RAM del VLM 552 MiB, arranque 1,7 s.

*El OCR «acierta» el gráfico solo porque el nombre del mes aparece escrito; no sabe cuál barra es la mayor: es un acierto de palabras, no de comprensión.

Lectura: el OCR basta y es ~5 veces más rápido cuando la respuesta es TEXTO escrito (códigos de error, totales, fechas, trazas); falla con la información visual (estado de un interruptor, conteo de objetos, botones sobre color) y pierde palabras sobre fondos de color. El modelo visual acierta todo eso y comprende interfaces en español. Accesibilidad (título de la ventana activa por hyprctl, `core/pantalla.accesible`) solo da el título, no el contenido. Conclusión: conservar el orden de `core/pantalla.leer`: accesibilidad → OCR → modelo visual solo cuando el OCR no saca texto útil o la pregunta es visual (`pregunta_visual`). El modelo visual cabe (552 MiB) y se arranca bajo demanda. Con razonamiento activado (por defecto de la plantilla) hace falta `chat_template_kwargs: {"enable_thinking": false}` para respuestas rápidas: con un tope de 120 tokens el razonamiento consume todo y la respuesta sale vacía.

Límites: imágenes sintéticas limpias, una sola corrida, CPU. No se midió Vulkan ni pantallas reales (no se captura la pantalla sin petición expresa).
