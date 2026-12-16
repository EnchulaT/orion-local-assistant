# Orión (BMO): ideas y plan para la próxima versión

Dec 14, 2026 · @Nala

## Cómo usar este documento

Este documento es una guía de hacia dónde quiere ir Nala con la próxima versión de BMO, su asistente de voz local, que pasa a llamarse **Orión**. No es un plan para cumplir al pie de la letra. Está pensado para pegarlo entero en GPT Astra.

**Para GPT Astra:**

- Las ideas de Nala y las propuestas de Claude son puntos de partida, no límites. Si encuentras algo mejor (otro modelo, otra arquitectura, otro orden), propónlo y explica por qué. Nala lo verifica y lo prueba.
- Haz lo que creas mejor para llevar este proyecto al máximo, y consulta a Nala antes de las decisiones importantes.
- Donde el documento dice "conviene", "propuesta" o "usar X", léelo como una recomendación que puedes cambiar.
- Lo único fijo son las condiciones de Nala: todo local y sin internet; 8 GB de RAM como máximo práctico (hasta 12 GB si vale la pena); nada para otros sistemas operativos por ahora; y preguntarle antes de cualquier acción que borre algo o cambie su servidor.

* Lo que dice "Nala quiere" son sus palabras o ideas, tomadas de una llamada de voz.
* Lo que dice "Hoy" sale de las sesiones de Claude Code del 11 y 12 de diciembre de 2026 en el portátil. No se revisó el código directamente, así que hay que confirmarlo en el repositorio.
* Lo que dice "Propuesta" son ideas de Claude, con fuentes al final.
* Fuera de alcance por ahora: cualquier versión para otros sistemas operativos.

Pedido sugerido para GPT Astra: "Lee todo, revisa el repositorio `be-more-agent-personal`, dime qué harías distinto o mejor de lo que propone este documento, consúltame lo importante y arma la fase 1 con tareas pequeñas, cada una con su prueba."

## Qué es BMO hoy

BMO ya funciona en un portátil con Arch Linux (Wayland), todo local, y usa unos 3,5 GB de RAM. Datos tomados de las sesiones del 11 y 12 de diciembre; hay que confirmarlos en el código.

| Pieza | Hoy | Nota |
| --- | --- | --- |
| Código | Python, `~/Proyectos/be-more-agent-personal`, `agent.py`, 471 tests | Sin commits de los últimos cambios |
| Modelo principal | Bonsai 2B (1 bit) en `llama-server` de llama.cpp, en CPU | \~0,9 GB de RAM |
| Router de herramientas | Modelo pequeño entrenado en Kaggle | \~0,2 GB; sigue entrenado con herramientas viejas |
| Modelo grande en disco | Qwen3.5-4B Q4\_K\_M (2,74 GB) | Descargado, todavía sin usar |
| Candidatos de charla | Tiny Aya Global, Arcee Trinity Nano | Se iban a comparar a ciegas |
| Voz a texto | Nemotron 3.5 ASR streaming (NVIDIA); Whisper queda como respaldo | Las frases inventadas ("Pon Bad Bunny en YouTube") salen del respaldo, no de Nemotron |
| Detección de voz | Silero VAD |  |
| Texto a voz | Piper |  |
| Palabra de despertar | Modelo propio con dos "cabezas": "bmo" y "Oriel" | 90 % en validación, 0,6 falsas por hora |
| Memoria | SQLite local + contexto corto de 3 turnos | +23 ms por turno |
| Funciones | Recordatorios, timers, búsqueda web (ddgs), control del televisor, abrir apps, modo charla, "culebrita" (ventana WebKit) |  |
| RAM total | \~3,5 GB: `agent.py` 2,1 GB, Bonsai 0,9 GB, router 0,2 GB | Margen de \~4,5 GB |

**Problemas vistos en los logs del 11 y 12 de diciembre**

1. Las búsquedas dicen "No encontré información" aunque sí hay resultados: Bonsai 2B no sabe resumirlos.
2. Los recordatorios se guardan casi literales, con muletillas ("por ahí que tienes que…"). La causa: se apagó la extracción con el modelo porque Bonsai 2B inventaba datos.
3. En la prueba real, 13 de 15 activaciones las disparó la cabeza de "bmo" y solo 2 la de "Oriel".
4. El router se equivoca: "paga el televisor" (era "apaga") lo prendió; "al modo charla" lo apagó; "abre Google" abrió Google Maps; el "por favor" se mete en el nombre de la app.
5. Una frase hace una sola cosa: "baja el volumen y luego apágalo" solo bajó el volumen.
6. En modo charla ignora frases dichas bajito, tira autocorrecciones como basura y repite cierres como "¿Qué necesitas hacer hoy?".
7. Tarda 3 a 6 s en empezar a hablar cuando busca en la web.

Había un plan esperando aprobación: sonido de aviso, borrar recordatorios por número, varias órdenes en una frase, cola de lo que se dice mientras procesa, y una herramienta `encargar` que pasa tareas de solo lectura a un "trabajador" en segundo plano.

## La visión de Nala

Nala quiere un asistente propio, 100 % local, que se sienta como hablar con alguien que entiende y que haga casi cualquier cosa en su PC, su casa y su servidor.

- **Nombre:** el asistente y la palabra de despertar pasan de "Oriel" a **"Orión"**.
- **Conversación:** fluida, que responda bien y entienda el contexto, no "como si no supiera lo que está pasando".
- **Voz:** que reconozca bien su voz y transcriba casi perfecto, más realista que ahora.
- **Hace cosas:** "abre YouTube y pon *Inevitable* de Shakira", "abre Spotify y pon tal canción", "prende el televisor y pon salsa en YouTube".
- **Trabaja solo:** que también actúe en segundo plano, no solo cuando se le habla.
- **Recuerda:** que guarde lo que Nala le cuenta y se le pueda dar información de lo que hace para que la conozca.
- **Servidor de casa:** "no puedo entrar a Jellyfin, ¿puedes ver si el proceso se paró?" → que lo revise y, si Nala se lo pide, lo reinicie. Las tareas grandes las pasa a un modelo más potente.
- **Se mejora a sí mismo:** un modelo en segundo plano que programe sus propias herramientas y vea qué puede mejorar, "esa especie de singularidad, entre comillas".
- **Modelos a elección:** que cualquiera conecte el suyo, por ejemplo un modelo de pensamiento: Qwen 3 en la gráfica de Nala, uno más grande a 200 tokens por segundo en la de otra persona.
- **Celular:** una app propia para usar a Orión desde el teléfono, "una especie de copia de Claude Duet, pero exclusiva para mí".
- **Velocidad:** optimizar el computador, el modelo y el motor de inferencia; reescribir en Go o Rust lo que sea más rápido; limpiar y reducir el código.
- **Transparencia:** ver qué pasa en cada paso del proceso.
- **Apariencia:** se quita la idea del gusanito; quizá un círculo. Una personalidad chévere; el diseño lo verá con artistas reales.

## Requisitos y restricciones

Todo tiene que caber en 8 GB de RAM como máximo práctico (Nala acepta hasta 12 GB si vale la pena) y correr sin internet.

| Requisito | Meta propuesta | Cómo medirlo |
| --- | --- | --- |
| RAM total en uso | ≤ 6 GB típico, ≤ 8 GB en pico | Suma de RSS de todos los procesos de Orión |
| Despertar | ≥ 95 % de aciertos a 3 m, ≤ 0,5 falsas por hora | Grabaciones por distancia + 8 h de ruido de casa |
| Transcripción | Errores por palabra (WER) ≤ 6 % con la voz de Nala | Conjunto fijo de 200 frases grabadas por Nala |
| Respuesta | Primera palabra hablada en ≤ 1,2 s para órdenes y ≤ 2 s para charla | Log con tiempos por etapa |
| Privacidad | Nada sale de la máquina salvo búsquedas web y escalamientos que Nala apruebe | Lista de conexiones salientes |
| Seguridad | Ninguna acción que borre, pague o reinicie sin confirmación | Pruebas de las reglas de permiso |

**Por confirmar:** el modelo exacto del portátil, la CPU, la RAM total y si tiene gráfica. Nala mencionó "Qwen 3 en mi gráfica", pero hoy todo corre en CPU. Las notas de otra sesión hablan de un HP ProBook 6300b sin confirmar.

## Áreas de trabajo

Cada área junta lo que Nala quiere con una propuesta concreta. Las fuentes están en "Hallazgos".

### 1. Voz: escuchar, entender, hablar

- **Nala quiere:** transcripción casi perfecta, que entienda mucho mejor lo que dice y no se equivoque tanto. Ve dos caminos: un modelo más rápido que Nemotron, o entrenar Nemotron con su voz.
- **Hoy:** BMO usa **Nemotron 3.5 ASR streaming** (0,6B parámetros), la alternativa rápida que le gustó a Nala. Transcribe mientras ella habla, en español y con puntuación. Las frases inventadas de los logs vienen del respaldo de Whisper, no de Nemotron.
- **¿Algo más rápido?** No encontré un modelo de código abierto para español que sea más rápido y igual de preciso. Nemotron ya entrega texto en bloques desde 80 ms, y Parakeet v3, aunque tiene un poco menos de error (3,45 % contra 4,1 a 4,9 % en FLEURS español), no transcribe en streaming. La demora que se siente viene más de esperar a que Nala termine de hablar y del modelo de lenguaje que de Nemotron.
- **Recomendación: quedarse con Nemotron y adaptarlo a Nala, en este orden:**
  1. **Ajustes sin entrenar:** fijar el idioma en español (da menos error que la autodetección) y probar bloques de 320 o 560 ms.
  2. **Quitar el respaldo de Whisper** o exigirle más confianza, porque es el que inventa frases.
  3. **Reforzar palabras (word boosting):** NeMo permite pasar una lista de frases clave ("Orión", "Jellyfin", "apaga el televisor", nombres de apps y de personas) que el modelo favorece al decodificar, sin reentrenar. La variante por flujo funciona con modelos RNN-T en streaming como Nemotron. Hay que confirmar que corre bien en CPU.
  4. **Corrección con reglas y el modelo de lenguaje:** errores típicos como "paga" → "apaga" se corrigen con una tabla fija, y el router recibe la lista de órdenes posibles para elegir la más cercana.
  5. **Guardar datos desde ya:** cada turno guarda el audio y lo que Nemotron entendió. Nala corrige los errores desde el tablero, y eso arma su propio conjunto de entrenamiento.
  6. **Entrenar con adapters:** con NeMo se agregan módulos pequeños y se entrenan solo esos, con el modelo original congelado. Necesita poca data y poco cómputo, y si sale mal se apagan y vuelve el modelo original. NVIDIA habla de 20 a 100 horas para un acento; para una sola voz bastaría menos, pero eso hay que medirlo. Se entrena en una GPU prestada (Kaggle, como el router) y se exporta para usarlo en el portátil.
- **Verificar la voz de Nala** (ECAPA-TDNN): los logs dicen "sin perfil de voz". Con perfil, Orión solo obedece órdenes sensibles si la voz es la de Nala, y la tele no le puede dar órdenes.
- Hablar mientras piensa: mandar al texto a voz la primera oración apenas exista, no la respuesta completa.
- Probar **Kokoro** (82M parámetros, español) frente a Piper para una voz más natural.

### 2. Palabra de despertar "Orión"

- **Nala quiere:** cambiar "Oriel" por "Orión".
- **Propuesta:** grabar "Orión" por distancias (el guion `grabar_wakeword.py` ya existe), entrenar y medir. Probar falsas activaciones con palabras parecidas: "avión", "camión", "opinión", "razón". Si fallan, usar "Oye Orión".
- Arreglar primero por qué dispara la cabeza de "bmo" cuando Nala dice "Oriel".

### 3. Entender bien y responder bien

- **Nala quiere:** conversación fluida, que entienda lo que pasa.
- **Propuesta: dos modelos, uno al frente y otro de fondo.** Bonsai 2B responde al instante ("Listo, lo anoto") y deja un trabajo en una cola. Qwen3.5-4B (ya descargado) toma el trabajo en segundo plano, entiende el recordatorio, lo resume y lo guarda en la memoria. Es la idea de Nala y encaja con el "trabajo de fondo" del área 6.
  - **Cola de trabajos:** una tabla en SQLite (`pendiente`, `en curso`, `hecho`, `falló`) con el texto literal de Nala, la hora en que lo dijo y el tipo de trabajo. Al guardarse en disco, sobrevive si se reinicia el agente.
  - **Qué hace el modelo de fondo:** saca `{qué, cuándo, repetir}` con **salida estructurada** (JSON forzado con gramática de llama.cpp), y la fecha se calcula con código, no con el modelo. Luego escribe el recordatorio y un resumen en la memoria, guardando también la frase literal. Así se acaban los recordatorios literales.
  - **RAM con los dos cargados (estimado, hay que medirlo):** hoy BMO usa unos 3,5 GB (agent.py 2,1, Bonsai 0,9, router 0,2). Qwen3.5-4B en Q4\_K\_M pesa 2,74 GB, más unos 0,5 GB de contexto y búferes. Total: unos 6,5 a 7 GB. Cabe en 12 GB con margen; en 8 GB queda justo. Si no cabe: cargar Qwen solo cuando haya trabajos y descargarlo después (tarda unos segundos en arrancar, pero va de fondo), o usar Qwen3.5-2B.
  - **CPU:** los dos corren en el mismo procesador. Conviene que el trabajo de fondo corra con menos hilos y baja prioridad, y se pause mientras Nala habla, para no frenar las respuestas de Bonsai.
  - **Inconveniente 1:** Bonsai confirma antes de que exista el recordatorio. Por eso conviene que diga "Listo, lo anoto" y no invente la hora ("te aviso a las 5"). Cuando Qwen termina, Orión puede confirmar en una línea o mostrarlo en el tablero.
  - **Inconveniente 2:** si el recordatorio es para muy pronto ("en 2 minutos"), la cola puede llegar tarde. Las horas simples ("en 10 minutos", "a las 5") se resuelven al instante con código, y solo lo ambiguo va a Qwen.
  - **Si Qwen no logra entenderlo:** reintenta una vez; si vuelve a fallar, guarda la frase literal marcada como "sin hora" y Orión le pregunta a Nala ("¿A qué hora te recuerdo lo de la pastilla?"). Nunca se pierde la frase.
  - Lo mismo sirve para otros trabajos lentos: resumir la conversación del día, ordenar la memoria o revisar el servidor.
- Varias órdenes en una frase: el modelo devuelve una lista de acciones, no una sola.
- Personalidad: una "ficha de personaje" en el prompt del sistema con 5 a 10 ejemplos de cómo habla Orión, revisada con los artistas.

### 4. Memoria

- **Nala quiere:** que recuerde lo que le cuenta, poder darle información de lo que hace, y que no se vuelva lento. Pensó en MemPalace.
- **Propuesta:** MemPalace sirve: es local, licencia MIT, guarda el texto tal cual y en el banco de pruebas LongMemEval encuentra el dato correcto entre los 5 primeros el 96,6 % de las veces sin usar un modelo de lenguaje. Para que no pese, usar su almacén `sqlite_exact` y el modelo de embeddings pequeño `minilm` (\~30 MB) en vez de ChromaDB.
- Buscar en memoria en paralelo con la transcripción y pasar al modelo solo 3 a 5 recuerdos. Medir el costo como hoy (+23 ms).
- Importar cosas de Nala: notas, calendario, historial de comandos, lo que ella decida.

### 5. Hacer cosas en la PC y la casa

- **Nala quiere:** "abre YouTube y pon…", Spotify, prender la tele y poner salsa.
- **Propuesta:** YouTube en el PC: buscar el primer resultado con `yt-dlp` y abrir el enlace. Spotify de escritorio: controlarlo con MPRIS (`playerctl`). Televisor: si es Android o Google TV, ADB permite prender, abrir apps y mandar teclas.
- Para apps sin API: control por el árbol de accesibilidad de Linux (AT-SPI), que funciona en Wayland con `ydotool`.
- **Pregunta abierta:** marca y sistema del televisor.

### 6. Trabajo en segundo plano

- **Nala quiere:** que actúe solo, no solo con órdenes.
- **Propuesta:** un "trabajador" (la herramienta `encargar` ya planeada) más un programador de tareas con disparadores: hora, evento (el servidor no responde, llegó un mensaje) o rutina aprendida. Empieza con permisos de solo lectura y avisa con un sonido.

### 7. Servidor de casa

- **Nala quiere:** que revise si Jellyfin se paró y lo reinicie si se le pide.
- **Propuesta:** un pequeño servicio en el servidor con una lista cerrada de acciones (`estado`, `logs`, `reiniciar jellyfin`), una cuenta SSH propia sin contraseña de administrador y confirmación por voz antes de reiniciar.
- Escalar lo grande a un agente de código en la nube. Nala ahora usa ChatGPT Plus, así que Codex CLI es una opción, igual que Claude Code.

### 8. Modelos a elección

- **Nala quiere:** que cada quien conecte su modelo.
- **Propuesta:** todo habla con una API compatible con OpenAI (llama-server, Ollama, vLLM y LM Studio la ofrecen). Un archivo de configuración asigna un modelo a cada rol: `router`, `charla`, `pensador`, `trabajador`. Se puede apuntar a otra máquina de la red.

#### Mejorar los modelos de ahora

- **Nala quiere:** un modelo de charla para Orión que sea más rápido y hable mejor que Bonsai 2B. Bonsai es rápido (más que Granite) y bueno con las tools, pero como BMO ya tiene router, el modelo que conversa no necesita ser bueno con tools.
- **Propuesta:** el router manda las órdenes con tools a Bonsai y la charla a un modelo pequeño elegido por velocidad y por cómo habla en español. Qwen3.5-4B sigue de fondo.
- **Candidatos para la charla (hay que medirlos con frases reales de Nala):**
  - [LFM2 de Liquid AI](https://www.liquid.ai/en/blog/liquid-foundation-models-v2-our-second-series-of-generative-ai-models) (350M, 700M y 1,2B): mezcla convoluciones y atención. Liquid dice que decodifica hasta 2 veces más rápido que Qwen3 en CPU, probado con llama.cpp. Entrenado con español. Licencia gratis para empresas con menos de 10 millones de dólares de ingresos. También existe la serie LFM2.5.
  - [Qwen3.5 0.8B o 2B](https://rits.shanghai.nyu.edu/ai/qwen-3-5-small-models-9b-parameters-that-beat-120b/): 201 idiomas, Apache 2.0, y comparte familia con el modelo de fondo.
  - [Gemma 4 E2B](https://huggingface.co/google/gemma-4-E2B-it): 2,3B parámetros efectivos (5,1B contando embeddings), más de 35 idiomas listos, 67,4 en MMMLU, tools nativas y entrada de audio de hasta 30 s. Apache 2.0. Puede ocupar más RAM de lo que sugiere su tamaño efectivo.
  - Bonsai 1,7B de 1 bit (0,24 GB) si lo que más importa es la velocidad.
- No encontré una comparación pública de estos modelos contra Bonsai 2B en conversación en español. Hay que hacer una prueba a ciegas con 30 a 50 frases de Nala: tokens por segundo en su portátil, tiempo hasta la primera palabra y cuál suena mejor.
- **Cómo mejorar los modelos que ya hay:**
  1. **LoRA con las conversaciones de Nala:** entrenar un adapter pequeño con sus charlas reales y las respuestas corregidas, en una GPU prestada (Kaggle, como el router). llama.cpp carga adapters LoRA al arrancar (`--lora`), así que el modelo base no cambia.
  2. **Destilación:** Qwen3.5-4B de fondo (o un modelo grande en la nube, una sola vez) escribe buenas respuestas con la voz de Orión, y el modelo pequeño se entrena con ellas.
  3. **Cuantización:** comparar Q4\_K\_M, Q5\_K\_M e IQ4 con una matriz de importancia (imatrix) hecha con texto en español de Nala. No aplica a Bonsai, que ya nace en 1 bit.
  4. **Decodificación especulativa** `ngram-mod` (ver la tabla de hallazgos).
  5. **Prompt y router:** un prompt de sistema corto que quede en caché en llama-server, para que la primera palabra salga antes, y que el router decida también cuándo hace falta el modelo de fondo.
- **RAM:** un modelo de charla de 0,35B a 2B suma entre 0,3 y 1,5 GB aproximadamente, según el modelo y la cuantización. Hay que medirlo junto con Bonsai, el router y Qwen de fondo.

### 9. Celular

- **Nala quiere:** una app propia, tipo Claude Duet.
- **Propuesta:** fase 1, un bot de Telegram (ya estaba en pendientes). Fase 2, una app web instalable (PWA) servida por Orión y alcanzable solo por Tailscale: chat, nota de voz, ver tareas y logs. El celular manda audio y Orión responde con texto y voz.

### 10. Velocidad y código

- **Nala quiere:** lo más rápido posible; Go o Rust donde ayude; código más limpio.
- **Opinión de Claude:** primero medir. La inferencia ya corre en C++ (llama.cpp). El mayor gasto visible es `agent.py` con 2,1 GB, probablemente por cargar modelos dentro de Python. Pasar el audio a sherpa-onnx en Rust ahorra RAM y latencia; reescribir el resto antes de medir puede costar semanas sin ganancia.
- Rápido sin reescribir: decodificación especulativa sin modelo extra (`ngram-mod` en llama-server), caché del prompt del sistema, modelos siempre cargados, gobernador de CPU en `performance`.

### 11. Ver qué pasa

- **Nala quiere:** ver qué pasa durante el proceso.
- **Propuesta:** un log por turno en JSON con tiempos de cada etapa (despertar, VAD, transcripción, router, modelo, voz), el texto entendido, la acción y el resultado. Un tablero web local que lo muestre en vivo y permita volver a escuchar el audio de un error.

## Hallazgos de la investigación

Los cambios con más impacto son afinar Nemotron y quitar el respaldo que inventa frases, verificar la voz de Nala y usar Qwen3.5-4B para entender y resumir. Todo lo de esta tabla corre local.

| Pieza | Candidato | Dato clave | Tamaño | Licencia |
| --- | --- | --- | --- | --- |
| Voz a texto (actual) | [Nemotron 3.5 ASR streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) | Streaming en bloques de 80 ms a 1,12 s; WER en FLEURS español 4,11–4,87 % con el idioma fijo | 0,6B parámetros | OpenMDW-1.1 |
| Reforzar palabras | [Word boosting de NeMo (GPU-PB)](https://docs.nvidia.com/nemo/speech/latest/asr/asr_customization/word_boosting.html) | Lista de frases clave al decodificar, sin reentrenar; versión por flujo para RNN-T en streaming | — | — |
| Adaptar a una voz | [Adapters de NeMo](https://docs.nvidia.com/deeplearning/riva/user-guide/docs/tutorials/asr-finetune-conformer-ctc-adapter-nemo.html) | Entrena solo módulos pequeños; el modelo original no se pierde; poca data. [NVIDIA](https://perspectives.nvidia.com/nemotron-speech/task/faq/how-much-training-data-do-i-need-to-fine-tune-a-multilingual-streaming-asr-model/) habla de 20–100 h para un acento | Pequeño | — |
| Voz a texto (comparado) | [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | WER en español 3,45 % (FLEURS); no es streaming | \~680 MB INT8 | CC BY 4.0 |
| Motor de audio | [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | ASR, TTS, VAD, palabra clave, verificación de hablante; Rust, Go, Python, C; falta confirmar que corra Nemotron | Depende de los modelos | Apache 2.0 |
| Verificar la voz | [ECAPA-TDNN de SpeechBrain](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb) | Error igual 0,80 % en VoxCeleb1 | Pequeño | Apache 2.0 |
| Texto a voz | [Kokoro](https://tts.ai/blog/open-source-text-to-speech-guide-2026/?lang=es) | Soporta español; el más liviano de la lista | 82M parámetros | Apache 2.0 |
| Modelo de lenguaje | [Qwen3.5 0.8B / 2B / 4B / 9B](https://rits.shanghai.nyu.edu/ai/qwen-3-5-small-models-9b-parameters-that-beat-120b/) | 201 idiomas; el 9B saca 66,1 en BFCL-V4 (llamado de funciones) | 4B ≈ 2,7 GB en Q4 | Apache 2.0 |
| Modelo de lenguaje 1 bit | [Bonsai de PrismML](https://rits.shanghai.nyu.edu/ai/prismmls-1-bit-bonsai-llms-8b-model-in-1-15-gb/) | Entrenado en 1 bit; 8B pesa 1,15 GB y 4B 0,57 GB; calidad sin pruebas independientes | 0,24–1,15 GB | Apache 2.0 |
| Memoria | [MemPalace](https://github.com/MemPalace/mempalace) | Texto literal; 96,6 % R@5 en LongMemEval sin LLM; servidor MCP; backend `sqlite_exact` | Embeddings 30–300 MB | MIT |
| Velocidad | [Decodificación especulativa de llama.cpp](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/docs/speculative.md) | `ngram-mod` no necesita segundo modelo y usa \~16 MB | — | MIT |
| Televisor | [Android TV por ADB (Home Assistant)](https://www.home-assistant.io/integrations/androidtv) | Abrir y cerrar apps, teclas y comandos de shell; requiere activar depuración ADB | — | — |
| Control del escritorio | [linux-desktop-mcp](https://pypi.org/project/linux-desktop-mcp/) | Lee el árbol de accesibilidad (AT-SPI) y hace clic o escribe; Wayland con `ydotool`; versión alfa | — | MIT |

Notas:

- Las cifras de error de Nemotron y Parakeet son de NVIDIA; hay que medirla con la voz y el micrófono de Nala.
- Kokoro tiene cifras de velocidad solo en GPU; hay que probarlo en esta CPU frente a Piper.
- MemPalace no publica cifras de RAM ni de latencia. Su README advierte que solo GitHub, PyPI y mempalaceofficial.com son oficiales.
- La integración de Android TV advierte que ADB por el puerto 5555 no va cifrado: solo en la red de casa.

## Más allá de las tools

Nala preguntó si el modelo puede hacer cosas de otra forma que no sean solo herramientas. Sí: hay seis formas, y se pueden combinar.

1. **Código como acción (CodeAct):** el modelo escribe un pequeño programa en Python que se ejecuta en una caja aislada, en vez de elegir una herramienta de una lista. Puede combinar varias acciones y corregirse con el resultado. En el artículo original subió hasta 20 % la tasa de éxito frente a las herramientas en JSON ([CodeAct](https://arxiv.org/abs/2402.01030v3)). Encaja con "baja el volumen y luego apágalo".
2. **Biblioteca de habilidades:** cuando un programa funciona y pasa sus pruebas, se guarda con nombre y descripción ("poner\_salsa\_en\_tv"). La próxima vez se reutiliza en vez de improvisar. Así Orión "programa sus propias herramientas" sin tocar su núcleo.
3. **Control por accesibilidad:** para apps sin API, Orión lee los botones y campos de la pantalla y hace clic o escribe ([linux-desktop-mcp](https://pypi.org/project/linux-desktop-mcp/)). Más fiable y liviano que mirar capturas de pantalla.
4. **Servidores MCP:** en vez de programar cada integración, Orión se conecta a servidores MCP que ya existen (MemPalace trae uno). Orión también puede ofrecer el suyo, para que Claude Code o Codex usen sus funciones.
5. **Automatizaciones por eventos:** reglas que se disparan solas ("si Jellyfin no responde 5 minutos, revísalo y avísame"). El modelo las propone; Nala las aprueba una vez.
6. **Delegar a otro agente:** para tareas largas, Orión escribe un encargo y lo pasa a un agente de código (Claude Code, Codex) o a un modelo más grande en otra máquina, y luego resume el resultado.

### Auto-mejora con límites

La idea de "singularidad" de Nala existe en investigación: la Darwin Gödel Machine reescribe su propio código y prueba cada cambio, y pasó de 20 % a 50 % en SWE-bench, siempre con caja aislada y supervisión humana ([DGM](https://arxiv.org/abs/2505.22954)). Para Orión se propone un ciclo más simple:

1. El trabajador revisa los logs de la semana y encuentra fallos repetidos.
2. Propone un cambio en una rama aparte (o una habilidad nueva).
3. Corre los 471 tests más un conjunto fijo de frases grabadas por Nala.
4. Si mejora y no rompe nada, le muestra a Nala el antes y después.
5. Solo con el sí de Nala se une al código principal. Nunca se aplica solo.

## Llevar a Orión a otro nivel

Nala quiere que Orión no se quede en abrir aplicaciones, sino que sorprenda. Estas ideas corren en local con lo que ya hay. La RAM es aproximada y hay que medirla.

1. **Sugerencias por patrones del día:** Orión nota lo que Nala repite (pone música al estudiar, revisa el servidor en la noche) y lo ofrece a tiempo: "¿Te pongo tu lista de estudio?". Necesita guardar eventos en SQLite y un trabajo nocturno de Qwen de fondo. RAM extra: casi nada.
2. **Saber qué hay en pantalla:** leer el título de la ventana y el árbol de accesibilidad para entender "esto" o "resume lo que estoy leyendo". Una captura con un modelo de visión solo si hace falta. RAM: casi nada con accesibilidad; 2 a 3 GB más con visión.
3. **Conectar lo que Nala ha dicho:** "Hace dos semanas dijiste que querías aprender X; encontré esto". Usa la memoria literal (MemPalace o SQLite) con embeddings. RAM: 30 a 300 MB.
4. **Resumen de la mañana y de la noche por voz:** recordatorios del día, estado del servidor y pendientes, leídos con Piper o Kokoro. Lo prepara Qwen de fondo. RAM extra: casi nada.
5. **Notar el tono de la voz:** si Nala suena cansada o apurada, Orión responde más corto o más suave. Necesita un modelo pequeño de emoción en la voz (unos cientos de MB; GPT Astra puede buscar uno que funcione bien en español). Para Nala es importante que se pueda apagar, que no guarde audio y que nunca tome decisiones por sí solo con eso.
6. **Aprender rutinas:** a qué hora se levanta, cuándo estudia, cuándo ve series, para no interrumpir en mal momento y adelantarse. RAM extra: casi nada.
7. **Metas de varios pasos en segundo plano:** "Averigua por qué Jellyfin va lento y dime qué harías". Orión trabaja en la cola de fondo y entrega un informe corto. Usa Qwen de fondo y CodeAct en caja aislada.
8. **Personalidad que crece:** la ficha de personaje se ajusta cada semana con lo que a Nala le gustó o no, y ella aprueba los cambios. RAM extra: nada.

**Seguridad:** todo lo que actúa por su cuenta se limita a sugerir. Lo que cambia algo (reiniciar, borrar, escribir a alguien) espera el sí de Nala, cada función tiene interruptor para apagarla y los datos se quedan en su equipo.

**Pregunta abierta para GPT Astra:** con estas piezas y menos de 8 a 12 GB de RAM, ¿qué ideas más atrevidas propones para que Orión sorprenda de verdad?

## Seguridad

Orión va a tener acceso a archivos, al servidor y a su propio código, así que necesita reglas fijas desde la fase 1.

| Nivel | Ejemplos | Regla |
| --- | --- | --- |
| Leer | Estado de Jellyfin, espacio en disco, procesos, logs | Libre |
| Cambiar algo reversible | Volumen, abrir apps, poner música, recordatorios | Libre si la voz es la de Nala |
| Cambiar algo importante | Reiniciar un servicio, instalar algo, mover archivos | Confirmación por voz ("¿Reinicio Jellyfin?" → "sí") |
| Destructivo o dinero | Borrar, pagar, enviar mensajes a otros | Confirmación en la pantalla o el celular, nunca solo por voz |
| Su propio código | Habilidades nuevas, cambios al núcleo | Rama aparte + tests + aprobación de Nala |

- **Caja aislada:** el código que escribe el modelo corre en un contenedor o con `bubblewrap`, sin red y sin acceso al disco fuera de una carpeta.
- **Servidor:** cuenta SSH propia con lista cerrada de comandos; nunca `root` ni contraseñas guardadas en el prompt.
- **Voz de otros:** la tele, un video o una visita no deben poder dar órdenes; por eso la verificación de hablante.
- **Lo que lee no manda:** una página web, un correo o un log nunca son órdenes para Orión, aunque lo parezcan.
- **Celular:** solo por Tailscale o el bot de Telegram con lista de usuarios permitidos; nada abierto a internet.
- **Registro:** cada acción que cambia algo queda en el log con quién la pidió y cómo se confirmó.

## Hoja de ruta por fases

Esta hoja de ruta es una sugerencia y GPT Astra puede cambiar el orden. Cada fase termina con una medición contra las metas de "Requisitos" antes de pasar a la siguiente.

**Fase 0: medir (1 a 2 días)**

1. Log por turno con tiempos de cada etapa y RAM por proceso.
2. Conjunto fijo de prueba: 200 frases de Nala grabadas, con lo que debería pasar en cada una.
3. Medir hoy: WER de Nemotron con la voz de Nala y cuántas veces entra el respaldo, latencia, aciertos del router, de qué están hechos los 2,1 GB de `agent.py`.

**Fase 1: que funcione bien (1 a 2 semanas)**

1. Orión como nuevo nombre y palabra de despertar.
2. Afinar Nemotron (español fijo, tamaño de bloque), quitar el respaldo de Whisper, reforzar palabras clave, empezar a guardar audios corregidos y verificar la voz de Nala.
3. Bonsai al frente y Qwen3.5-4B de fondo con una cola de trabajos: recordatorios con salida estructurada, resúmenes y memoria.
4. Varias órdenes por frase; arreglar los errores del router de los logs.
5. YouTube, Spotify y tele con habilidades probadas.
6. Tablero web local para ver cada turno.

**Fase 2: memoria y segundo plano**

1. MemPalace con `sqlite_exact` y `minilm`; medir el costo en ms.
2. Trabajador en segundo plano con permisos de solo lectura y disparadores.
3. Servicio del servidor con lista cerrada de acciones y confirmación por voz.
4. Bot de Telegram para usarlo desde el celular.

**Fase 3: acciones avanzadas**

1. Código como acción en caja aislada y biblioteca de habilidades.
2. Control por accesibilidad para apps sin API.
3. Servidores MCP y delegación a Claude Code o Codex.
4. Configuración de modelos por rol para que otros conecten el suyo.

**Fase 4: rendimiento y producto**

1. Motor de audio en Rust con sherpa-onnx, solo si la fase 0 muestra que Python es el cuello de botella.
2. Decodificación especulativa y ajustes del sistema.
3. App web instalable para el celular por Tailscale.
4. Adaptar Nemotron a la voz de Nala con adapters cuando haya suficientes audios corregidos, y ciclo de auto-mejora con aprobación de Nala.
5. Nueva apariencia (círculo) y personalidad con los artistas.

## Preguntas para GPT Astra

1. Después de revisar el repositorio, ¿qué ocupa los 2,1 GB de `agent.py` y qué se puede sacar de Python?
2. ¿Vale la pena reescribir alguna parte en Rust o Go, o basta con mover el audio a sherpa-onnx? Justifícalo con mediciones.
3. ¿Qué modelo de lenguaje recomiendas para cada rol (router, charla, pensador, trabajador) dentro de 8 GB, y cómo los probarías a ciegas con frases de Nala?
4. ¿CodeAct en caja aislada o herramientas en JSON para un modelo de 4B? ¿Cómo evitarías que el código generado haga daño?
5. ¿MemPalace o seguir con la memoria SQLite actual mejorada? Compáralos en RAM, latencia y calidad.
6. ¿Cómo diseñarías el ciclo de auto-mejora para que nunca rompa a Orión?
7. ¿Qué arquitectura propones para la app del celular, empezando por Telegram?
8. ¿Cómo entrenarías "Orión" para que no se active con "avión" o "camión"? ¿Y cómo adaptarías Nemotron a la voz de Nala con pocos datos y sin GPU propia?
9. ¿Qué modelo de charla pondrías al frente en vez de Bonsai 2B, dejando a Bonsai solo para las tools? ¿Y cómo mejorarías los modelos actuales (LoRA con conversaciones de Nala, destilación, cuantización, prompt y router)?
10. ¿Qué ideas propones para llevar a Orión a otro nivel, más allá de abrir aplicaciones?

**Datos que Nala debe completar antes de empezar**

- Modelo del portátil, CPU, RAM total y si tiene gráfica.
- Marca y sistema del televisor.
- Qué corre en el servidor de casa además de Jellyfin, y cómo se entra hoy.
- Con qué tamaño de bloque y modo de idioma corre Nemotron hoy.
- Si Spotify es la app de escritorio o la web, y si la cuenta es Premium.

## Fuentes

- [Nemotron 3.5 ASR streaming 0.6B (ficha en Hugging Face)](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b)
- [Word boosting en NeMo](https://docs.nvidia.com/nemo/speech/latest/asr/asr_customization/word_boosting.html)
- [Afinar un modelo de voz con adapters (tutorial de NVIDIA Riva)](https://docs.nvidia.com/deeplearning/riva/user-guide/docs/tutorials/asr-finetune-conformer-ctc-adapter-nemo.html)
- [Cuántos datos hacen falta para afinar un ASR en streaming (NVIDIA, respuesta generada con IA: verificar)](https://perspectives.nvidia.com/nemotron-speech/task/faq/how-much-training-data-do-i-need-to-fine-tune-a-multilingual-streaming-asr-model/)
- [Moonshine v2 (arXiv)](https://arxiv.org/abs/2602.12241)
- [NVIDIA Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)
- [OpenWhispr: Parakeet vs Whisper vs Nemotron](https://openwhispr.com/es/blog/parakeet-vs-whisper-vs-nemotron)
- [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)
- [SpeechBrain ECAPA-TDNN](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb)
- [Guía de texto a voz de código abierto 2026](https://tts.ai/blog/open-source-text-to-speech-guide-2026/?lang=es)
- [Modelos pequeños Qwen 3.5](https://rits.shanghai.nyu.edu/ai/qwen-3-5-small-models-9b-parameters-that-beat-120b/)
- [Bonsai 1 bit de PrismML](https://rits.shanghai.nyu.edu/ai/prismmls-1-bit-bonsai-llms-8b-model-in-1-15-gb/)
- [MemPalace](https://github.com/MemPalace/mempalace)
- [Decodificación especulativa en llama.cpp](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/docs/speculative.md)
- [Integración Android TV de Home Assistant](https://www.home-assistant.io/integrations/androidtv)
- [linux-desktop-mcp](https://pypi.org/project/linux-desktop-mcp/)
- [CodeAct: Executable Code Actions Elicit Better LLM Agents](https://arxiv.org/abs/2402.01030v3)
- [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954)
- [LFM2 de Liquid AI](https://www.liquid.ai/en/blog/liquid-foundation-models-v2-our-second-series-of-generative-ai-models)
- [Gemma 4 E2B (ficha en Hugging Face)](https://huggingface.co/google/gemma-4-E2B-it)
