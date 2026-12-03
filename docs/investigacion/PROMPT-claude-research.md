# Pedido para Claude Research (copiar todo lo que está debajo de la línea)

Cuando termine, guarda el resultado completo (en markdown) en
`docs/investigacion/claude-research-2026-12-03.md`.

---

Quiero un catálogo amplio de tecnologías más nuevas (sobre todo de 2025 y 2026) que podrían servir para
mejorar un asistente de voz local que estoy construyendo. **No filtres ni juzgues**: si algo podría
servir, inclúyelo; yo decido después qué me interesa. Prefiero que sobre a que falte.

## El proyecto

BMO es un asistente de voz en español (Colombia) que corre 100 % local en un portátil Linux (Arch,
escritorio Hyprland/Wayland con PipeWire). Hardware: Intel Alder Lake (16 hilos), 23 GB de RAM, GPU
integrada Intel Iris Xe (sin NVIDIA), parlantes USB y micrófono del portátil. Restricciones actuales:
todo local, liviano, sin PyTorch en el agente (solo ONNX o GGUF), y respuesta lo más rápida posible.
Objetivo a futuro: que se parezca a un «Jarvis», capaz de crear sus propias herramientas y mejorarse a
sí mismo (con aprobación humana).

Cada pieza y lo que usa hoy:

| Pieza | Hoy |
|---|---|
| Wake word («bmo») | openWakeWord + una cabeza propia (regresión logística sobre sus embeddings), entrenada con la voz del usuario |
| Detección de voz y fin de turno | Silero VAD (ONNX) + Smart Turn v3.2 (ONNX) |
| Transcripción (STT) | whisper.cpp large-v3-turbo con Vulkan (~3 s por frase); alternativa probada: Parakeet TDT 0.6B v3 int8 vía sherpa-onnx |
| Modelo de lenguaje | Ollama con granite4.1:3b (tool calling nativo); ~8 tok/s con un prompt de 3.300 tokens |
| Herramientas (tool calling) | registro propio en Python con atajos por regex + tools nativos de Ollama |
| Voz (TTS) | Piper (piper-tts 1.8, ONNX), voz es_MX; entrenando una voz propia (ajuste fino de Piper) |
| Interrumpir mientras habla (barge-in) | wake word durante la respuesta + cancelación de eco de PipeWire (WebRTC) |
| Interfaz | tkinter: ventana fija de 800×480 con caras en imágenes fijas por estado (se quiere una ventanita animada que aparezca solo al llamarlo) |
| Memoria | JSON con los últimos turnos de conversación |
| Visión | cámara + modelo de visión en Ollama (moondream) |
| Búsqueda web | DuckDuckGo (ddgs) + resumen con el LLM |
| Domótica | control de una TV Samsung por la red local |

## Qué quiero por cada pieza (y también ideas nuevas que no reemplazan nada)

Para cada hallazgo:
- Qué es y qué parte del proyecto toca (o si es una idea nueva).
- Enlace (repositorio, artículo o página) y fecha o versión.
- Si corre local en CPU o en GPU integrada Intel (y con qué: ONNX, GGUF, OpenVINO, Vulkan…), y cuánta
  RAM necesita, si se sabe.
- Qué podría mejorar: rapidez, calidad, consumo, funciones nuevas.
- Si soporta español.

Ideas que también quiero que explores, aunque no reemplacen nada de lo de arriba: modelos de voz a voz
(end-to-end), verificación de hablante (que solo me obedezca a mí), agentes que crean y prueban sus
propias herramientas, memoria a largo plazo para asistentes, aceleración en Intel (OpenVINO, IPEX-LLM,
NPU), LLMs pequeños nuevos con buen tool calling en español, motores de inferencia más rápidos que
Ollama en CPU/iGPU, interfaces animadas livianas para Linux/Wayland, y cualquier otra cosa que veas
útil para un asistente de voz local en 2026.

Organiza el resultado por pieza, con una tabla por pieza y una sección final de «ideas nuevas».
