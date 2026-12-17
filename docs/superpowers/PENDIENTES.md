# Archivo de BMO · diciembre de 2026

Se conservan los antecedentes técnicos, preferencias e ideas sin aprobar. Para continuar usa la [guía de Orión](../../ORION-2.0-GUIA-DE-IMPLEMENTACION.md). Ninguna tarea de este archivo está activa por sí sola.

## 3. Qué está hecho y qué no (para no repetir trabajo)

| Plan (`docs/superpowers/plans/`) | Estado |
|---|---|
| `2026-12-02-bmo-tiempo-real.md` | Hecho (código). Las casillas no se marcaron. No ejecutar. |
| `2026-12-03-continuacion-sonnet.md` | Hecho. |
| `2026-12-03-probar-tecnologias-nuevas.md` | Hecho lo importante (Nemotron, Ollama Vulkan). Lo que queda está en la Tarea E. |
| `2026-12-04-bugs-tele-recordatorios-desaparece.md` | Hecho (commits `cf26174`, `a8439fa`, `bd7fac3`, `9128326`, `d285ec9`, `7ae61b2`). |
| `2026-12-04-entender-mi-voz.md` | Hecho salvo la Tarea 2 (= Tarea D aquí) y la 4 (opcional). Detalle: `.superpowers/sdd/2026-12-04-entender-mi-voz/progress.md`. |
| `2026-12-04-voz-bmo-calidad.md` | A1–A5 hechos (Tarea A); faltan A6 (elegir de oído) y A7 (instalar). |
| `2026-12-06-bugs-tts-y-cara.md` | T1–T4 (voz) hechos y sin commitear; C1 = Tarea B (hecha, falta vista del usuario), C2 = Tarea C, C3 en E. |
| `2026-12-06-tts-streaming.md` | Cerrado: MeanVC2 descartado por el usuario. No seguir. |

`docs/superpowers/ESTADO-2026-12-02.md` es el historial largo; consúltalo solo si necesitas el porqué
de una decisión vieja.

## 4. Trampas conocidas

- `core/config.py` no exporta `CURRENT_CONFIG`: en scripts usa `from core.config import load_config; C = load_config()`.
- El binario `piper/piper` (1.2.0) aborta con las voces nuevas de BMO: el agente usa la librería `piper-tts`.
- Kaggle: 30 h de GPU por semana, se renueva el sábado (`bash voz_bmo/kaggle.sh cuota`).
- Si cambias el código del agente, el BMO que esté abierto no se entera: hay que reiniciarlo.
- `models/vc/` (MeanVC2, ~3 GB) ya no se usa; se puede borrar si el usuario lo aprueba.

## 5. Sesión 2026-12-11: lógica de BMO (LLM, router, caché)

- Rama de respaldo de voz: `voz/guardado-2026-12-11` (sin push). Quitar voz de esta rama: **pendiente
  del OK del usuario** (lista propuesta en la conversación: `voz_bmo/`, sus tests y los benchmarks de TTS).
- Hecho, sin commitear: caché del prompt en disco con llama-server (`llm/llamacpp.py`,
  `"llm_backend": "llamacpp"`, apagado por defecto): primer turno 23–35 s → 3,4 s
  (`benchmarks/results/llm_cache_disco.md`). Falta probarlo con voz.
- Router sin entrenamiento (`llm/router.py`): solo en benchmarks; como filtro no conviene
  (`benchmarks/results/router.md`, `eleccion_tools.md`).
- Bonsai 2 2B/4B Q2_0 en `models/llm/` (LFM2.5 se borró: no sirvió). BitNet: pendiente del OK.
- **Router FunctionGemma 270M conectado a BMO** (`llm/router_fg.py`, `"router_tools": true`; turno
  `_turno_router` entre atajo y LLM). Los números y textos libres no se le creen: los saca
  `corregir_args` con las reglas de `core/numeros_habla.py`. Si dice «sin tool», el LLM conversa sin
  tools ni few-shots (Bonsai 2B con tools delante responde nombres de tools).
- Datos del router: sintéticos (`router_bmo/generar_datos.py`) + frases reales de `logs/`
  (`router_bmo/datos_reales.py` → `router_bmo/privado/reales.jsonl`, etiquetas a mano en
  `router_bmo/privado/etiquetas.json`; todo privado, dataset privado de Kaggle). Las frases de
  evaluación (`benchmarks/privado`) nunca entran al entrenamiento.
- **Reentrenar tras agregar tools:** `bash router_bmo/reentrenar.sh` (~30 min, todo de una vez).
- Prueba actual del usuario (`config.local.json`): `llm_backend: llamacpp` con
  `models/llm/Ternary-Bonsai-2-2B-Q2_0.gguf` + router. Para volver a granite con Ollama: borrar
  `llm_backend`, `llamacpp_modelo` y `router_tools` de `config.local.json`.
- **Phonon (Gradium) como motor de voz** (`audio/tts_phonon.py`, `"tts_motor": "phonon"`, paquete `ptts`):
  modelo `hf://gradium/phonon-40m-es` (pide aceptar condiciones en Hugging Face) y voz
  `models/voces/vozcolombiana.safetensors` (hecha por la usuaria en Gradium Studio). Si falla, Piper.
  Volver a Piper: quitar `tts_motor` de `config.local.json`. Phonon va en streaming (`ColaTTS` acepta
  un iterador de pedazos) con `phonon_hilos` 6; el router con `router_hilos` 3. Frase del clima con la
  CPU ocupada: primer audio 6,5–8,5 s → 0,3–0,4 s.
- **Rediseño (2026-12-11, hecho):** se quitó el personaje BMO (cara, ventana tk, `faces/`, sonidos,
  voz Piper de BMO, personalidad en los prompts). Respaldo: rama `bmo/guardado-2026-12-11` (sin push).
  Queda: wake word «bmo», Phonon + vozcolombiana, router, Bonsai 2B, sin interfaz gráfica
  (`gui/vista_consola.py`). Siguiente: interfaz HTML nueva (una culebrita; al «buscar» la cabeza
  persigue la cola formando un círculo, como un «cargando»). En disco quedan sin usar
  `piper/bmo*.onnx` (122 MB; la usuaria pidió dejarlos). `voz_bmo/` se borró (2026-12-11, OK de la usuaria);
  la CLI de Kaggle quedó en `router_bmo/.venv-kaggle`.
- Modo charla (logs 2026-12-11): el filtro rechazaba a la usuaria (parecido de voz 0,50–0,64, nivel
  0,025–0,039 hablando bajo, una frase con «estoy» ×3 tomada por alucinación). Ahora `charla_voz_min`
  None, `charla_nivel_min` 0,025, `charla_palabras_min` 1 y la regla de repeticiones pide ≥ ⅓ del texto.
  Ojo: sin chequeo de voz puede colarse más la tele.
- TTS: la limpieza ya no borra «¿» «¡» (Phonon los usa para la entonación).
- Wake word «Oriel»: no es un cambio de config; hay que grabar positivos con
  `benchmarks/grabar_wakeword.py` y reentrenar la cabeza (`benchmarks/entrenar_wakeword.py`, local).
  Pendiente del OK de la usuaria.
- **Celular (prueba):** `remoto/` (HTTPS autofirmado en :8443, solo red local, pulsar-para-hablar o
  texto; `"remoto_activo": true` en config.local.json). Requiere abrir el puerto en ufw (sudo, lo hace
  la usuaria). Siguiente paso posible: Tailscale para certificado real y uso fuera de casa.
- 451 tests en verde (se borraron los tests de voz_bmo).

## 6. Ideas NO aprobadas (2026-12-12): no implementar sin el sí de la usuaria

- **Autoaprendizaje:**
  - Registro de hábitos (qué pide, a qué hora) con **máximo una sugerencia al día**.
  - Guardar las correcciones de la usuaria («no, era la tele») como ejemplos nuevos del router
    (entran al próximo `router_bmo/reentrenar.sh`).
  - Comprobar el resultado real de cada acción (¿la tele sí prendió?, ¿la app abrió?) en vez de darla
    por hecha.
  - Revisión nocturna de errores de los logs y reentreno, solo si pasa una batería de pruebas fija.
  - Herramientas propias escritas por el agente en un sandbox, que se activan **solo con el sí** de la
    usuaria.
- **Que Oriel hable por sí mismo (pasos Jarvis):**
  a. En modo charla, terminar con una pregunta o una oferta.
  b. Tras 20 s de silencio, «¿necesitas algo más?», y luego salir del modo charla diciéndolo.
  c. Ofrecer un recordatorio cuando ella mencione algo con fecha (parser de fechas + confirmación sí/no).
  d. Sugerencias al volver (detector de presencia) con límite por hora, horas de silencio y «ahora no» /
     «hoy no».

## 7. Lista de pendientes guardada por la usuaria (2026-12-12)

Estado al escribirla. «Hecho esta noche» = sin commit, con tests; lo demás **no está aprobado** salvo
que se diga.

1. **Wake word «Oriel»:** reentreno con las 40 grabaciones **sin filtro de Whisper** (la usuaria lo
   pidió así: todas dicen «Oriel»), pliegues de la validación cruzada en paralelo y carga de las dos
   palabras a la vez para que «bmo» siga funcionando hasta que pruebe Oriel. *Hecho esta noche.*
2. **Pasos Jarvis a–d:** ver sección 6. No aprobados.
3. **Memoria larga local** liviana (SQLite + FTS5; sqlite-vec o Mem0 local quedan como opción si no
   alcanza), guardada en segundo plano tras responder, latencia medida antes/después; contexto corto de
   2 → 3 turnos. *Hecho esta noche* (aprobado por la usuaria).
4. **Ejecutar todos los tool calls que pida el modelo, en orden** (hoy solo corre el primero), más un
   bucle para pasos que dependen del anterior.
5. **TV Samsung UN60AU8000KXZL, control ampliado:** todas las teclas del control por WebSocket; abrir un
   video exacto de YouTube por ID con DIAL; abrir un canal de YouTube (buscar su último video con
   yt-dlp, o escribir en el buscador de la app); enlace directo a un título/episodio de Netflix
   (depende del firmware, dudoso: «pon un episodio de Dr. House» probablemente necesite navegar con
   teclas); escribir texto en el teclado de la TV. Ejemplos de la usuaria: «abre Netflix y pon un
   episodio de Dr. House», «abre YouTube en el canal de Franco Escamilla».
6. **Control del PC:** ya existe (apps, apagar/reiniciar/suspender, ver pantalla); revisarlo.
7. **Internet:** búsqueda con SearXNG local; vigilancia de páginas con changedetection.io (servicios
   nuevos: preguntar antes).
8. **Bot de Telegram** para mensajes (no WhatsApp no oficial).
9. **Modelo más grande:** Qwen3.5-4B para el día a día; gpt-oss-20b para escribir herramientas propias
   en un sandbox, solo con el sí de la usuaria (descargas > 300 MB: preguntar).
10. **Interfaz de la culebrita** como ventana transparente siempre encima. *Hecho esta noche* (ui/).
11. **Página del celular:** la usuaria aún debe abrir el puerto 8443 en ufw; Tailscale espera su OK.
12. **Voces de Gradium:** hombre joven colombiano; hombre de ~60 años con acento chileno suave.
13. **Solo ideas, sin plan:** Raspberry Pi + micrófono ReSpeaker en el segundo piso; que Oriel hable por
    los parlantes de la TV.
14. **Recordatorios «habladitos»:** con sus palabras, al prender, al preguntar «¿qué recordatorios
    tengo hoy/mañana?», y «¿y eso para cuándo?» si no tienen fecha. *Hecho esta noche.*

### Resultado de la noche 2026-12-12 (sin commit; 471 tests en verde)

- **Oriel:** `models/wakeword_oriel.npz`, 40 clips, validación cruzada en 5 pliegues en paralelo
  (~1 h 10 min con la CPU entera). Punto elegido: umbral 0,8 y 4 fragmentos → acierto 90 %, 0,6 falsas
  por hora en ruido de la casa, 1/49 frases normales, 2/340 clips de «bmo», 18/100 palabras parecidas.
  `config.local.json` carga las dos palabras (`wake_word_head` lista). Para dejar solo Oriel, quitar
  `wakeword_cabeza.npz` de esa lista. Informe: `benchmarks/entrenar_wakeword.py --palabra oriel --informe …`.
- **Memoria:** `benchmarks/results/memoria.md`: primer token 866 ms → 889 ms (+23 ms) con 3 turnos y
  los datos de la memoria; búsqueda en SQLite 0,3 ms. La extracción con LLM (+58 ms, mala calidad con
  Bonsai 2B) queda apagada: se guarda la frase de la usuaria tal cual.
- **Recordatorios y culebrita:** hechos (ver puntos 10 y 14). La culebrita no se pudo ver en pantalla
  (estaba apagada): se comprobó que la capa se crea abajo a la izquierda y el dibujo en Chromium headless.
