# Orión 2.0 · Estabilización, integración y entrega

**Esta guía define el orden de trabajo.** Consulta el [registro de estado](docs/orion/TAREAS.md) para elegir la primera fila R elegible y el [historial de evidencia](docs/orion/PROGRESO.md) para comprobar lo medido. En la primera sesión empieza por **R01**. En las siguientes retoma la fila en curso. Conserva los avances existentes y los criterios de aceptación de A–J. Los informes históricos, los planes de BMO y los ejemplos de esta guía no son listas de trabajo activas.

## Cómo retomar

1. Lee `AGENTS.md`, `CLAUDE.md` y las instrucciones aplicables. Desde la raíz registra revisión y árbol inicial. Separa cambios ajenos y archivos locales. No restaures ni limpies el árbol.
2. Lee la fila R, sus fichas A–J, el procedimiento por ID y la política de fase pertinente. Comprueba los prerrequisitos en el código y las pruebas. Los hallazgos de la auditoría estática de `c1e676f` son hipótesis que debes reproducir. Si el defecto ya está resuelto, demuestra la cobertura y evita reimplementar.
3. Obtén una línea base al iniciar la fase y al cambiar de entorno o revisión. Registra fallos previos y restricciones del entorno. No ejecutes instaladores, servicios ni benchmarks como diagnóstico automático. Algunos scripts de medición arrancan incluso con `--help`.

```bash
git rev-parse --show-toplevel
git status --short
git rev-parse HEAD
./venv/bin/python -m pytest tests -q
```

4. Trabaja una unidad por vez siguiendo el [ciclo por tarea](#ciclo-por-tarea). Si la fila contiene varias entregas, registra subtareas como R02.a y R02.b en su celda de avance. Continúa hasta cerrar el alcance autorizado o agotar las tareas elegibles. Ante un bloqueo indica el requisito exacto y sigue con otra fila independiente. Una dependencia de integración requiere la ruta conectada y probada. Las pruebas físicas se exigen para los cierres que las especifican.
5. Al terminar cada unidad actualiza el registro y añade al final del historial el resultado, la reversión y el siguiente paso. Revisa el último relevo contra el árbol real antes de obedecerlo. Evita crear planes, copias de estado o relevos paralelos.

## Hoja de ruta

La columna «Requiere» de R determina el orden de las correcciones. Un guion permite empezar de forma independiente. Las dependencias A–J describen la construcción original. Para módulos existentes verifica el contrato que necesitas sin esperar a que se recertifique toda la fase. Por ejemplo, inicia R01 con los datos sintéticos de J19 y R02 con la recuperación existente de G06. Revalida sus conexiones en R13. Para desarrollo pendiente respeta las dependencias originales y las puertas obligatorias. La auditoría encontró 123 de 176 fichas declaradas hechas, cuatro en progreso y 49 pendientes. Es una fotografía previa a la reclasificación, no una medida de funcionalidad. H14 es una ampliación opcional de las 175 tareas originales.

### 1. Seguridad, encargos y agenda

| ID | Requiere | Trabajo y prueba de salida |
|---|---|---|
| R01 | — | **P0 · J20/J21.** Lee `core/aislamiento.py`, `core/_aislado_hijo.py`, `core/revision_codigo.py` y sus pruebas. Demuestra con una herramienta sintética inocua si el módulo se importa antes de aplicar las restricciones. Limita desde el inicio mediante el sistema operativo los archivos visibles, escritura, red, procesos, memoria y tiempo. Si falta aislamiento efectivo, rechaza la ejecución. Verifica importación y llamada, error, salida excesiva, limpieza y uso legítimo. J21 debe impedir incorporar cambios sin aislamiento válido, pruebas y aprobación explícita de la versión revisada. |
| R02 | — | **P0 · G07/G16.** En `core/trabajos.py` inserta el encargo condicionado directamente en espera en una transacción. Prueba dos hilos sincronizados, clave repetida y reinicio. Luego conecta `MonitorDescargas.eventos` a la cola desde el servicio real. Asocia descarga e ID, distingue éxito, cancelación y estancamiento. Si el monitor está apagado o el destino es ambiguo, explica o pregunta antes de prometer. Prueba desde `tools/encargar.py` con dos descargas temporales simultáneas, sin llamar manualmente a `notificar` desde la prueba. Solo el encargo correcto se libera una vez. |
| R03 | R02 | **G02/G03.** Expón consulta y cancelación desde agente y tablero. Resuelve ID o «último» sin adivinar. Incluye pendientes, en espera y en curso. Distingue detener de descartar el resultado. Verifica permisos, doble cancelación, carrera con finalización, evento tardío y reinicio sin reactivación ni anuncio de éxito. |
| R04 | — | **G05/G06/G08/G18.** Reutiliza el recibo de voz de D12 en cola y centro de avisos. Persiste resultado y entrega pendiente atómicamente. Pasa a enviando y confirma solo tras reproducción completa. Ante interrupción, caída o fallo conserva el resultado, limita reintentos y distingue entrega incierta. Prueba reinicio en cada transición, recibos tardíos, grupos, vídeo y recuperación de incidentes. No anuncies éxito con resultado vacío o incompleto. |
| R05 | — | **D03/D12–D16/D21/D23.** En `tools/recordatorios.py` conserva el evento de regreso hasta poder comunicarlo, incluso tras reinicio. Simula ausencia → regreso durante vídeo → pausa sin segunda ausencia. Repite con conversación, silencio, aplicación y fallo TTS. Separa pantalla, voz y finalización. Impide que un recibo antiguo pise una edición, aplazamiento o nueva ocurrencia. Verifica que «ya lo hice» se refiera a un aviso efectivamente comunicado y respete permisos y ambigüedad. |
| R06 | — | **D07/D17/D18.** En `core/trabajos.py` reconcilia `actual.repetir` con el campo estructurado `repite` de `core/recordatorios.py`. Define su representación en el esquema y prueba el procesador real con modelo simulado. Protege hora, negaciones, números y series diaria, semanal y mensual, incluido fin de mes. Comprueba que dos revisiones concurrentes no dupliquen la siguiente ocurrencia. |
| R07 | — | **G04/E27.** Mide primero un encargo ya iniciado cuando entra voz. Coordina STT, TTS, conversación y trabajador con pausa cooperativa o liberación segura y reanudación sin duplicar efectos. Incluye otros trabajos que carguen modelos. Comprueba turnos largos, fin de conversación, cancelación y ausencia de inanición. Compara p50, p95, pérdidas y RAM con E27 bajo igual carga. Diferir trabajos nuevos durante 45 s solo cubre parte del caso. |
| R08 | — | **F05/F07/G y privacidad.** Traza atajos, router, LLM, planes, teléfono, tablero y cola hasta el efecto. Centraliza validación de esquema, alcance, origen y permiso. Prueba citas, negaciones, voz ajena, autorización caducada, argumentos cambiados, modo sin internet y consultas locales con red interceptada. Exige cero efectos sensibles sin permiso y cero salidas accidentales. Repite tras R09–R12. |

### 2. Conectar y verificar el agente

| ID | Requiere | Trabajo y prueba de salida |
|---|---|---|
| R09 | R08 | **F01–F07/F14.** Integra clasificación, última intención, referencias, autocorrección, polaridad, preferencia local, validación y aclaración en la ruta real de `agent.py`. Conserva atajos seguros y contexto de agenda. Prueba «¿y mañana?», «el segundo», correcciones, negaciones por cláusula y los negativos de E05 desde la entrada del turno. Mide llamadas indebidas y aciertos positivos. |
| R10 | R09, R03 | **F08–F11.** Conecta `core/planes.py` a la ejecución múltiple con un único control de permisos y verificación de efectos. Ejecuta la frase obligatoria de §8 desde el agente con dobles en los dispositivos. Exige cuatro peticiones y diagnóstico local en cola. Inyecta fallo intermedio, permiso denegado, cancelación y corrección. Informa lo pendiente sin repetir pasos terminados. |
| R11 | R02–R06 | **D/G/H.** Valida migración y retorno SQLite, historial, recuperación sin duplicados y las siete situaciones D4 con H05/H06. Recorre G09–G18 desde el arranque, distingue consultas manuales de supervisión activa, verifica umbrales, recuperación y ausencia de avisos repetidos. Mantén los monitores opcionales. Prueba en sesión real escritorio, suspensión, batería y D23 cuando haya equipo. Conserva las pruebas ya documentadas de TV y Spotify. |
| R12 | R08 | **J01–J03/J06/J07/J09/J14/J15/J17–J19 y C13.** Divide por capacidad. Conecta memoria con vigencia, preferencias confirmadas, proveedores locales y llavero sin secretos, captura puntual autorizada y OCR antes de visión, correcciones del tablero, portal y sincronización con conflictos y reenvíos. Conecta fallos depurados a propuestas revisables. Prueba desde cada entrada real, con dobles solo en los límites. Valida navegador, celular y desconexión por separado. |
| R13 | R01–R12 | **Aceptación integrada.** Ejecuta el recorrido de voz simulado y remoto con agenda, planes, encargos y reinicios, incluyendo errores y denegaciones. Repite R08, comprueba D4 y revisa con el grafo los flujos cambiados y las pruebas faltantes. Conserva una regresión por fallo reproducido. Reporta por separado qué requiere aún hardware. |

### 3. Audio, voz y entrega

| ID | Requiere | Trabajo y prueba de salida |
|---|---|---|
| R14 | — | **A09–A12.** Conserva el perfil funcional. El modo monitor rechazó 39/49 dB pero dejó sin voz a PortAudio por `pulse` y se revirtió. Compara rutas de salida controladas con reproducción real, captura, efectos, recuperación tras desconexión, silencio y estado `caido`. Evita bucles y autoactivación. Documenta retorno antes de tocar PipeWire con autorización. Completa A12 y 60 min de reproducción con Spotify, YouTube, juegos y auriculares sin estática, fallos repetitivos ni pérdidas sostenidas. |
| R15 | — | **C01–C08.** Parametriza `benchmarks/auditar_corpus.py` para las referencias de 50 y 200, con errores reales detectables y estrato espontáneo separado. Verifica manifiestos locales sin publicar audio. Hay 200 tomas principales y 30 espontáneas utilizables documentadas. Preserva la reserva independiente. Conserva idioma español y búsqueda voraz como control. |
| R16 | R14, R15 | **C09–C17.** Vocabulario opcional, contexto, bloques y cierre, comparación de motores y segunda pasada selectiva antes de valorar entrenamiento. Referencia de validación de 150 tomas con WER 6,40 %, nombres y negaciones 87,5 %, números 97,5 %. Beam 2/4 dio WER 6,53/7,76 % con mayor latencia. Mide términos personalizados, negaciones y falsas sustituciones fuera de lista. Sigue C15–C17 y §5 con reserva intacta. |
| R17 | R14 | **B01–B14.** Verifica Alt Gr, activación por nombre, Superwhisper, sesión, distancia, voz baja y hablantes no autorizados. Separa calibración y evaluación independiente. Registra horas de exposición y acierto a tres metros según §4. Repite permisos por voz. |
| R18 | R17, R07, R10 | **I01–I15.** Implementa en orden el controlador Live, interrupciones, contexto y salida. Evalúa tono colombiano y TTS con el usuario en I10/I13. Realiza I15 durante 60 minutos con encargos y fallos controlados. |
| R19 | R07 | **E09/E11/E16/E28.** Reutiliza la [evaluación a ciegas](docs/orion/CALIFICACION-CHARLA.md). Ningún modelo ganó claramente. Compara naturalidad, contexto, instrucciones, latencia y RAM dentro del agente. E26 bajó de 7,5 a 4,2 tokens/s. En E27 la charla pasó de 1,8 a 10,7 s y el trabajador de 9,5 a 74,7 s. Separa mediciones aisladas de uso conjunto. Aplica §7 y demuestra reversión. Reabre descartes solo con nueva justificación. |
| R20 | R10, R16 | **F12/F13.** Genera datos del registro definitivo sin contaminar la reserva. Compara FunctionGemma con el router previo en órdenes independientes y negativos, herramientas, argumentos y efectos. Exige ≥95 % de acierto y conserva retorno al anterior. |
| R21 | R12 | **J04/J05/J08/J10–J13/J16 y H14 opcional.** Sigue dependencias por ID. Evalúa FTS5 antes de embeddings y OCR antes de visión. Prueba DeepSeek mediante transporte simulado, consentimiento de un turno, vista previa, límites y operación sin claves. Uso real solo por petición expresa. H14 requiere decisión independiente, revisión de condiciones vigentes y aislamiento de la voz y credenciales. Registra aparte lo condicional. |
| R22 | R13–R20 y requisitos aplicables de R21 | **Entrega.** Repite las regresiones con perfil definitivo, verifica puertas A, B, C, D e I15, versiones, permisos y reversión. Ejecuta las ocho horas integradas de §14. Publica cada objetivo con evidencia y límites. Si falta una prueba obligatoria deja abierta la aceptación correspondiente. |

### R19 · Comparación de Gemma 4

La [ficha de Google](https://gemma.ai/models/gemma-4/model-card/) incluye E2B, E4B, 12B, 26B A4B y 31B. El proyecto tiene el servidor local de llama.cpp en la revisión `c1d3746` y código para Gemma 4. Queda por probar la carga, plantilla y ejecución del artefacto exacto. La antigua retirada de Gemma en Ollama no acredita el rendimiento de estos GGUF.

1. **R19.a · Viabilidad.** Puede adelantarse sin R07. Verifica versión, licencias, espacio y memoria disponible. Antes de descargar, presenta los tamaños y pide autorización según E2. Prioriza [E2B IT QAT Q4_0](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/tree/main) de 3,35 GB. Considera [E4B IT QAT Q4_0](https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf/tree/main) de 5,15 GB solo si cabe con el resto de Orión. Los proyectores añaden 987 y 992 MB respectivamente. Los tamaños en disco no predicen el consumo total. Para 12B, 26B A4B y 31B documenta primero su viabilidad dentro de §1, contando los pesos completos incluso en MoE.
2. **R19.b · Texto primero.** Con autorización, ensaya un modelo por vez en perfil temporal sin proyector. Registra revisión, huella, plantilla nativa, cuantización, razonamiento, contexto, hilos y backend. Comprueba parada, historial y llamadas estructuradas sin ejecutar acciones. Compara con el perfil vigente, Tiny Aya y Qwen3.5-4B si están disponibles, con idénticos turnos, límites y carga. Mide arranque, tiempo hasta primer token y primera voz, p50/p95, RAM conjunta, errores, negativos E05 y calidad a ciegas. Distingue charla, herramientas y trabajador. Descarta o conserva por función según §7 y §14.
3. **R19.c · Opcional.** E2B y E4B admiten audio e imagen en la familia original. Comprueba por separado el soporte del motor, adaptador y proyector antes de ensayar C14 o J16 con datos autorizados. Mantén Nemotron, TTS y OCR de referencia. Repite bajo carga tras R07 antes de elegir en E28. No sustituyas modelos automáticamente por su puntuación publicada.

## Condiciones transversales

En «Requiere», los rangos incluyen ambos extremos. Las validaciones físicas pendientes no invalidan evidencia técnica ya obtenida. Pide autorización antes de cambiar PipeWire, activar servicios nuevos o usar dispositivos reales. Programa con el usuario las sesiones de audio, voz, batería, escucha y celular. Mantén los datos de voz y transcripciones en local. No incluyas en commits archivos personales, configuraciones de otras IA, `router_bmo/`, `tests/datos/`, corpus privados, registros, modelos ni credenciales. Si se autorizan commits, selecciona archivos explícitos y separa cada unidad. Para herramientas nuevas añade casos al corpus de ejecución y revisa sus pruebas y contadores. No debilites pruebas para cerrar una fila.

- **Audio y voz**. Supera la puerta A antes de calibrar voz. La revisión documental del corpus y la agenda pueden avanzar mientras esperas. Usa solo muestras autorizadas para el corpus. Las pruebas ordinarias recogen contadores y tiempos sin conversaciones permanentes.
- **Datos y modelos**. Cierra C antes de entrenar interpretación. Si C16 carece de justificación, documenta la decisión y registra en C17 la evaluación independiente de la referencia conservada. No atribuyas resultados a un candidato inexistente. Para E09–E17 sigue E2, comprueba disponibilidad real y agrupa descargas de más de 300 MB para autorización. No hagas descargas grandes ni commits sin permiso. Aplica los mismos controles a experimentos de otras fases.
- **Agenda**. Aplica D4 desde D12 con proveedores simulados y prueba de nuevo al integrar H06. En D09 verifica los 17 históricos previstos. Si el recuento difiere, documenta la discrepancia antes de sustituir el almacenamiento. Conserva una copia recuperable y verifica el retorno sin perder escrituras posteriores.
- **Permisos**. Aplica la matriz G a todas las fases. Usa dobles para efectos sensibles. Mantén inferencia local, presupuesto de memoria de §1 y restricciones de Spotify de §10. Implementa J08–J12 con transporte simulado hasta completar las protecciones. Una prueba real de DeepSeek también requiere petición explícita.
- **Bloqueos**. Si falta equipo, autorización, datos o una prueba prolongada, registra qué falta y continúa con la siguiente tarea independiente. Una simulación no acredita una prueba física. Para experimentos condicionales documenta por qué aplican o se descartan y qué alternativa validaste antes de continuar. Nunca saltes una puerta obligatoria.

## Ciclo por tarea

1. Marca el ID en curso y fija el resultado observable. Si abarca más de tres archivos de implementación, procura dividirlo en subtareas como D12.a y D12.b con pruebas propias. Mantén la aceptación del ID padre.
2. Consulta `semantic_search_nodes_tool(include_source=True, expand_neighbors=True)` con un símbolo de la fila o su módulo. Consulta `query_graph_tool(pattern="tests_for")` y `get_impact_radius_tool` para delimitar pruebas y dependientes. Si el grafo no está disponible, deja constancia y verifica directamente el código. Un resultado vacío no demuestra ausencia.
3. Lee implementación y pruebas reales. Si ya existe la función, verifica sus criterios antes de modificarla. En correcciones reproduce el fallo primero. En mediciones fija condiciones, unidad, duración y referencia antes de variar un parámetro.
4. Implementa el cambio mínimo reversible. Prueba camino normal, fallo y repetición cuando corresponda. Usa directorios temporales, reloj controlado y servicios simulados. Conserva la configuración previa para revertir solo lo que cambiaste.
5. Ejecuta pruebas específicas y después la suite completa. Ejemplo para A03 desde la raíz del repositorio.

```bash
./venv/bin/python -m pytest tests/test_bus.py -q
./venv/bin/python -m pytest tests -q
git diff --check
git status --short
```

6. Para cambios en `tools/` añade `./venv/bin/python check_tools.py`. Para audio o interfaz valida también con `./start_agent.sh` en la sesión real, tras verificar sus efectos y que no haya otra instancia compitiendo. Revisa el cambio con `detect_changes_tool`, `get_review_context_tool` y `get_affected_flows_tool`. Separa cambios propios de los preexistentes y revisa archivos nuevos por separado.
7. Actualiza ficha y progreso. Marca como validada solo con aceptación verificada, suite ejecutada y sin regresiones pendientes. Si falla una prueba previa, identifica la evidencia comparativa. Si hay regresión propia, corrígela o revierte tu cambio de forma localizada. Anota la siguiente tarea elegible.

### Relevo para copiar en PROGRESO.md

```markdown
#### Fecha y hora · ID · estado según TAREAS.md
- Objetivo y dependencias verificadas —
- Archivos y cambio respecto al estado inicial —
- Comandos, entorno, pruebas aprobadas, fallidas y omitidas —
- Evidencia de aceptación, referencia → resultado, unidades y tamaño de muestra —
- Permisos, riesgos y procedimiento de reversión —
- Bloqueo o justificación de no aplicabilidad —
- Próximo ID elegible y primer paso —
```

## Procedimientos por ID

Las rutas al inicio de cada fase son puntos de partida. Elige solo las pertinentes a la fila. En tareas experimentales adjunta el informe a la ficha aunque la configuración anterior gane.

### A · Audio estable

Explora `audio/bus.py`, `audio/fast_recorder.py`, `audio/cola_tts.py`, luego revisa `tests/test_bus.py`, `tests/test_cola_tts.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| A01 | - | Captura con wpctl status y pactl info la ruta predeterminada y con pactl list short sources los monitores. Dibuja entrada → filtros → consumidor y salida → dispositivo. Indica herramientas ausentes. |
| A02 | A01 | Compara tasa solicitada con la negociada, frames, latencia y capacidad de cola. Marca desconocidos y comprueba el arranque sin micrófono. |
| A03 | A02 | Inyecta status de desbordamiento y cola llena por separado en AudioBus._callback. Distingue pérdidas de entrada y descartes por suscriptor. Verifica muestras intactas y evita E/S en el callback. |
| A04 | A03 | Repite abrir, reproducir, cambiar salida y cerrar por separado. Correlaciona hora y operación con el error ALSA. Registra intentos sin fallo. |
| A05 | A04 | Agrupa mensajes por causa y rota registros nuevos. Fuerza una ráfaga y verifica límite, resumen y conservación de errores distintos. |
| A06 | A03 | Fija pista, volumen, ruta y duración. Compara cerrado, activo y en espera con RMS en pausas, picos, pérdidas por minuto y escucha humana. |
| A07 | A06 | Cambia solo AEC y repite A06. Guarda diferencias y devuelve el ajuste inicial. |
| A08 | A06 | Usa la misma señal a 48 kHz y remuestreada a 16 kHz. Verifica duración, continuidad entre bloques y carga. |
| A09 | A07,A08 | Contrasta monitor y referencia física sin reenviar la captura a la salida. Mide eco residual con música y vídeo, conserva voz cercana y revierte si hay realimentación. |
| A10 | A09 | Traza propietarios y cierre de captura, TTS y efectos. Solapa los tres y verifica que parar uno conserva los demás. |
| A11 | A10 | Simula desconexión, retorno y fallo persistente con stream_factory. Limita reintentos, aplica espera y prueba parada durante recuperación sin hilos duplicados. |
| A12 | A11 | Repite A06 por fuente y auriculares. Ejecuta la puerta A con registro de cortes y evaluación del oyente. |

### B · Activación

Explora `cara/control.py`, `agent.py`, `audio/fast_wakeword.py`, `audio/hablante.py`, `tools/charla.py`, luego revisa `tests/test_control.py`, `tests/test_agent.py`, `tests/test_charla.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| B01 | A12 | Amplía los manejadores de ServidorControl conservando ptt. Usa un socket temporal para inicio doble, fin doble y fin sin inicio. |
| B02 | B01 | Despacha al hilo de interfaz. Separa los eventos del antirrebote de handle_ptt_toggle. Comprueba liberación rápida, captura única y cancelación. |
| B03 | B02 | Identifica teclas y enlaces personales efectivos. Ensaya pulsación breve, sostenida, repetición y liberación antes de aplicar un cambio autorizado y reversible. |
| B04 | B03 | Cancela la espera de PTT ante una combinación. Prueba caracteres reales de la distribución y confirma cero envíos accidentales. |
| B05 | B04 | Comprueba ambos atajos de Superwhisper con Orión abierto y cerrado. Verifica una sola activación por atajo. |
| B06 | B02 | Simula coincidencia entre nombre y tecla. Comprueba un solo turno y reanudación del detector. |
| B07 | B06 | Parametriza las dos entradas a Live y su repetición. Comprueba que citarlas en una pregunta no cambia el modo. |
| B08 | B07 | Prueba la frase de salida aprobada y variantes. Comprueba retorno a espera y que una negación ambigua no cierre la aplicación. |
| B09 | B08 | Usa la ruta existente de apagado. Verifica liberación del socket, captura y trabajadores incluso al repetir la orden. |
| B10 | A12 | Inspecciona formato y disponibilidad sin volcar biometría. Prueba perfil ausente, corrupto y válido. |
| B11 | B10 | Separa sesiones de calibración y prueba con consentimiento. Mide aceptaciones y rechazos por distancia y nivel, fija umbral antes de evaluar. |
| B12 | B11 | Reproduce negativos etiquetados. Cuenta falsos despertares por hora de exposición y separa fallos del detector y del verificador. |
| B13 | B06,B12 | Coloca la decisión antes de cualquier efecto, incluido usuario_hablo. Prueba persona ajena, usuario y resultado incierto con herramientas espía. |
| B14 | B13 | Compara voz baja con el mismo conjunto negativo. Congela configuración y valida la puerta B con sesiones nuevas. |

### C · Reconocimiento

Explora `audio/stt_nemotron.py`, `audio/transcripcion.py`, `benchmarks/grabar_corpus.py`, `benchmarks/benchmark_stt_corpus.py`, luego revisa `tests/test_grabar_corpus.py`, `tests/test_transcripcion.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| C01 | - | Cuenta archivos legibles, referencias, tasas, duración y duplicados. Informa discrepancias con los 50 previstos sin modificar originales. |
| C02 | C01 | Asigna grupos por sesión y huella a particiones estables. Haz fallar la validación si se repite contenido al agregar datos. |
| C03 | C02,A12 | Solicita al usuario las tomas faltantes mediante el grabador existente. Reanuda por ID, revisa cada referencia y verifica el total real. |
| C04 | C02 | Añade un estrato espontáneo con vacilaciones y correcciones reales. Conserva literal y normalización por separado. |
| C05 | C02 | Etiqueta términos de la lista prioritaria y cuenta ejemplos por categoría y partición. |
| C06 | C03,C04,C05 | Fija normalización y versión del motor. Mide en validación WER como (sustituciones + omisiones + inserciones) / palabras de referencia. Desglosa aciertos por categoría. |
| C07 | C06 | Verifica tokens contra el vocabulario del modelo instalado. Ensaya acentos, espacios y términos desconocidos con Sherpa. |
| C08 | C07 | Compara las tres búsquedas con idéntico audio, hilos y calentamiento. Registra errores y latencia por frase. |
| C09 | C08 | Carga una lista opcional y prueba lista vacía, inválida y personalizada. Mide ganancias y falsas sustituciones fuera de lista. |
| C10 | C09 | Activa una lista por contexto. Cambia de dominio entre turnos y verifica que desaparezca el sesgo previo. |
| C11 | C10 | Varía bloque y detección de fin por separado. Mide tiempo desde fin de voz y palabras finales truncadas. |
| C12 | C11,E10 | Ejecuta los tres motores con las mismas particiones y condiciones. Indica incompatibilidades y reserva la evaluación final. |
| C13 | C02 | Vincula corrección a ID y versión en ui/tablero.py. Verifica edición y recarga sin incorporar automáticamente ejemplos de evaluación. |
| C14 | C12 | Define el disparador con validación. Mide cuántas frases pasan de error a acierto y viceversa, incluido el coste total. |
| C15 | C12 | Ensaya exportación mínima en entorno aislado y carga en el motor objetivo. Comprueba equivalencia de una muestra. |
| C16 | C15 | Si hay datos suficientes y mejora plausible, entrena fuera de la referencia. Guarda configuración, versión y vía de retorno. |
| C17 | C16 | Congela candidato y original. Evalúa una vez sobre reserva independiente, aplica las metas C y prueba volver al original. |

### D · Agenda

Explora `core/recordatorios.py`, `tools/recordatorios.py`, `agent.py`, `ui/tablero.py`, luego revisa `tests/test_recordatorios.py`, `tests/test_agent.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| D01 | - | Busca los tres casos reales en evidencia local permitida. Anonimiza y reproduce cada alta con almacén temporal. Si faltan, distingue pruebas sintéticas y deja pendiente la reproducción real. |
| D02 | D01 | Exige intención afirmativa antes de escribir desde cualquier ruta. Prueba los tres negativos, una cita y una petición válida con una sola alta. |
| D03 | D02 | Sigue las escrituras de avisado y hecho desde Vigilante hasta Almacen. Emite dos avisos y comprueba pendiente hasta completar explícitamente. |
| D04 | D03 | Avanza el reloj al día siguiente. Comprueba pendientes, vencidos y exclusión de completados tras recarga. |
| D05 | D03 | Rastrea usuario_hablo desde agent.py. Mueve el disparador al turno aceptado y prueba silencio, rechazo, eco y voz válida. |
| D06 | D02 | Conserva tema y periodo en la sesión. Prueba el seguimiento aprobado y un cambio de tema sin escrituras. |
| D07 | D02 | Compara datos protegidos antes y después de reformular. Si cambian, conserva el original. Inyecta fechas, cifras y negaciones alteradas. |
| D08 | D03,D04 | Define operaciones compatibles con Almacen, esquema versionado y transacciones. Ejecuta las mismas pruebas contra JSON temporal y SQLite temporal. |
| D09 | D08 | Importa una copia en transacción con clave de origen estable. Repite, interrumpe y reintenta. Compara IDs, campos y estados uno a uno. Conserva el JSON intacto. |
| D10 | D09 | Presenta históricos sin reactivarlos. Restaura uno seleccionado y verifica aislamiento frente a los demás. |
| D11 | D09 | Registra transición y motivo en la misma transacción. Fuerza rollback y comprueba que tampoco quede historial ficticio. |
| D12 | D11 | Guarda estado por ocurrencia y canal. Simula fallo antes y después de confirmar entrega. Usa deduplicación y reconcilia envíos inciertos antes de repetir. |
| D13 | D12 | Simula suspensión cruzando varios plazos y dos reinicios. Agrupa lo pendiente y ejecuta D4 con señales simuladas. |
| D14 | D13 | Pospón una ocurrencia identificada. Verifica que el plazo original deja de dispararse y el nuevo avisa una vez. |
| D15 | D13 | Resuelve fecha con reloj fijo y conserva campos no solicitados. Pregunta ante varios destinos. |
| D16 | D13 | Vincula la respuesta al último referente inequívoco. Con dos candidatos exige aclaración y conserva ambos. |
| D17 | D13 | Genera la siguiente ocurrencia con identidad propia. Prueba cruces de semana y reinicio sin duplicados. |
| D18 | D17 | Define con el usuario la regla para días inexistentes si afecta al resultado. Prueba febrero bisiesto y cambio de año. |
| D19 | D04 | Filtra por intervalos locales con inicio incluido y fin excluido. Prueba medianoche y límites semanales. |
| D20 | D19 | Consulta pendientes anteriores a ahora y separa los que vencen justo ahora. Repite tras reinicio. |
| D21 | D13 | Detecta transición de cerrada a abierta con proveedor simulado. Varias lecturas seguidas deben producir un solo aviso. |
| D22 | D13 | Prueba resumen desactivado, primer arranque y segundo arranque del día con acumulados. |
| D23 | D14–D22 | Conecta listado y edición al mismo almacén. Verifica actualización tras recarga, conflictos y las siete situaciones de D4. Repite con H06 cuando esté disponible. |

### E · Laboratorio

Explora `benchmarks/benchmark_models.py`, `benchmarks/benchmark_tools.py`, `benchmarks/benchmark_charla.py`, `llm/llamacpp.py`, luego revisa `tests/test_benchmarks_orion.py`, `tests/test_llamacpp.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| E01 | - | Lista artefactos locales y resultados en benchmarks/results. Identifica equivalencias por versión y huella antes de descargar. |
| E02 | E01 | Registra formato, origen, licencia, cuantización, tamaño y motor. Señala datos no comprobados. |
| E03 | E01 | Etiqueta diálogos independientes por tema y contexto. Separa ejemplos de ajuste y evaluación. |
| E04 | E01 | Extrae esquemas de tools/registry.py. Define herramienta y argumentos esperados o abstención con ejecutores simulados. |
| E05 | E04 | Añade citas, negaciones, ambigüedad y permisos denegados. Cuenta llamadas indebidas además de errores de argumentos. |
| E06 | E01 | Instrumenta arranque frío y caliente, CPU, memoria del conjunto y latencias extremo a extremo. Reporta tamaño de muestra y percentiles. |
| E07 | E03 | Mezcla respuestas con semilla registrada. Guarda la clave aparte hasta cerrar puntuaciones y prueba reconstrucción. |
| E08 | E05,E06,E07 | Genera informe por función con la tabla E. Normaliza a una escala común con mayor puntuación para mejores resultados. Prueba descartes y empates. |
| E09 | E02,E08 | Verifica el artefacto exacto según E2 y ensaya conversación con la línea base local. |
| E10 | E02 | Verifica formato de entrada e integración STT con una frase conocida antes de C12. Documenta si el artefacto no existe o es incompatible. |
| E11 | E09 | Repite E09 cambiando cuantización. Compara calidad, RAM y demora. |
| E12 | E08 | Justifica primero el coste. Mide diálogo y capacidad visual por separado con datos de prueba. |
| E13 | E08 | Mide planes válidos, tiempo de carga bajo demanda y liberación posterior. |
| E14 | E08 | Ejecuta E04 y E05 en español. Desglosa nombre, argumentos y abstención. |
| E15 | E08 | Compara resúmenes con hechos anotados y penaliza invenciones. |
| E16 | E08 | Usa E07 y compara naturalidad y conservación de contexto. |
| E17 | E08 | Usa frases idénticas y mide inteligibilidad, tiempo al primer audio y velocidad. |
| E18 | E06 | Fija modelo y contexto. Barre cantidades de hilos con repeticiones y mide contención. |
| E19 | E18 | Detecta topología real. Compara afinidad por proceso y predeterminada, restaura al terminar. |
| E20 | E18 | Verifica backend efectivo y capas transferidas a GPU. Compara parcial y total con CPU y RAM compartida. |
| E21 | E18 | Comprueba soporte SYCL y dispositivo efectivo con la misma carga. Marca cualquier ejecución que vuelva a CPU. |
| E22 | E18 | Compara CPU e iGPU con exportación compatible. Registra conversión y comprueba fidelidad. |
| E23 | E18 | Mantén familia y corpus fijos. Anota cuantizaciones incompatibles y curva de calidad frente a memoria. |
| E24 | E18 | Mide prefijos iguales y distintos, aciertos y primera respuesta. Verifica aislamiento entre sesiones. |
| E25 | E18 | Prueba los tres límites de contexto con entradas equivalentes y cercanas al límite. Registra truncamiento y pico. |
| E26 | E18 | Comprueba compatibilidad del borrador. Compara tasa de aceptación, velocidad neta y memoria adicional. |
| E27 | E18 | Solapa transcripción, síntesis, chat y encargo. Mide pérdidas, p95 y pico conjunto. |
| E28 | E08,E27 | Aplica filtros y pesos E a resultados disponibles. Repite con Orión activo y verifica retorno al perfil previo ante fallo. |

### F · Comprensión

Explora `llm/router.py`, `llm/router_fg.py`, `llm/contexto.py`, `tools/registry.py`, `core/permisos.py`, luego revisa `tests/test_router.py`, `tests/test_correcciones_router.py`, `tests/test_permisos_orion.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| F01 | E04,E05 | Crea matriz por clase con casos limítrofes y registra confusiones sin ejecutar efectos. |
| F02 | F01 | Guarda intención, entidades y alcance de sesión. Prueba continuidad, cambio de tema y reinicio. |
| F03 | F02 | Resuelve referencias sobre lista ordenada. Prueba índice inválido y dos referentes plausibles. |
| F04 | F02 | Sustituye solo el dato corregido. Prueba dos correcciones y conservación de los demás campos. |
| F05 | F01 | Evalúa polaridad por cláusula y prueba una orden positiva junto a una negada con espías. |
| F06 | F01 | Resuelve métricas del equipo con proveedor local. Bloquea red en la prueba y verifica cero intentos. |
| F07 | F01 | Comprueba herramienta, argumentos y autorización en el límite de ejecución. Rechaza nombres inventados y permisos vencidos. |
| F08 | F03–F07 | Representa pasos con ID, argumentos, dependencias y estado. Exige cuatro pasos en el ejemplo F y rechaza ciclos. |
| F09 | F08 | Ejecuta con dobles, valida resultados y bloquea dependientes tras fallo. Revalida permisos al actuar. |
| F10 | F09 | Inyecta un fallo parcial y contrasta el resumen con los efectos realmente observados. |
| F11 | F09 | Cancela entre pasos y corrige los pendientes. Verifica una sola ejecución de cada efecto previo. |
| F12 | C17,F07 | Genera ejemplos desde el registro vigente y transcripciones verificadas. Excluye reserva, duplicados y datos sensibles. |
| F13 | F12 | Entrena candidato aislado y compara con el router previo en órdenes independientes. Conserva la versión anterior y su configuración. |
| F14 | F10,F11 | Prueba preguntas de aclaración y abstención sin efectos. Repite toda la regresión F con el router elegido. |

### G · Encargos y supervisión

Explora `core/trabajos.py`, `core/trabajador.py`, `core/recursos.py`, `core/servidor_casa.py`, `tools/encargar.py`, luego revisa `tests/test_trabajos_orion.py`, `tests/test_encargar.py`, `tests/test_servidor_casa.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| G01 | - | Reabre una cola de prueba anterior. Verifica conservación de IDs y orden estable al empatar prioridades. |
| G02 | G01 | Compara consulta por ID con listado completo en cola vacía, mixta y terminada. |
| G03 | G01 | Cancela antes y durante ejecución. Reabre y verifica que no se reactive ni se anuncie éxito ficticio. |
| G04 | G01 | Simula inicio y fin de conversación. Mide carga y latencia antes y después de pausar y reanudar. |
| G05 | G01 | Asocia resultado con ID y comprobante mínimo sin secretos. Prueba fallos y resultados incompletos. |
| G06 | G03,G05 | Interrumpe antes y después del efecto. Reconcilia estado externo antes de reintentar y retén casos inciertos. |
| G07 | G06 | Persiste condición y evento consumido. Repite la notificación tras reinicio y exige un único trabajo. |
| G08 | G05,D12 | Aplica D4 a resultados acumulados. Prueba vídeo, pausa y reanudación sin aviso doble. |
| G09 | - | Simula descarga, conexión a corriente y equipo sin batería. Comprueba umbral y rearme. |
| G10 | - | Simula pico y presión sostenida. Identifica procesos y verifica que solo se proponga intervenir. |
| G11 | - | Usa espacio libre por volumen y prueba cruce y recuperación del umbral sin borrar archivos. |
| G12 | - | Inyecta carga sostenida y proceso desaparecido durante la lectura. Verifica aviso sin cierre. |
| G13 | - | Simula desconexiones transitorias, persistentes y recuperación sin generar tráfico de prueba no autorizado. |
| G14 | - | Usa comprobación de lectura autorizada. Distingue tiempo agotado, acceso denegado y servicio caído sin reiniciar. |
| G15 | G14 | Prueba lista de servicios permitidos y rechazo fuera de lista con dobles. |
| G16 | G07 | Detecta transición a finalizado. Distingue error, cancelación y éxito sin anuncios repetidos. |
| G17 | D13 | Lee próximas y vencidas con reloj simulado. Evita duplicar entregas del vigilante. |
| G18 | G08–G17 | Agrupa por origen e incidente, prioriza y rearma al recuperarse. Verifica reposo sin llamadas al modelo y niveles de autonomía de G. |

### H · Equipo y casa

Explora `tools/apps.py`, `tools/multimedia.py`, `tools/mis_tools/control_tv.py`, `tools/system_tools.py`, luego revisa `tests/test_system_tools.py`, `tests/test_control_tv.py`, `tests/test_youtube_tv.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| H01 | - | Analiza respuesta simulada de hyprctl en JSON. Maneja sesión ausente y varios monitores. |
| H02 | H01 | Valida destino y vuelve a consultar tras cambiar. Prueba destino activo y error. |
| H03 | H01 | Identifica ventanas por clase e ID. Maneja títulos cambiantes y varias instancias. |
| H04 | H03 | Mueve o enfoca el ID seleccionado y verifica el resultado. Prueba cierre concurrente. |
| H05 | - | Simula sesiones multimedia activas, pausadas, ausentes y simultáneas. |
| H06 | H05 | Cruza reproducción, aplicación activa y pantalla completa. Prueba música con otra ventana maximizada, vídeo y pausa. Repite D4 y G08. |
| H07 | - | Lee volumen antes y después en la salida correcta. Prueba límites, silencio y cambio de dispositivo. |
| H08 | - | Comprueba visibilidad desde el cliente oficial con la AU8000 disponible. Anota dispositivo y resultado sin credenciales. |
| H09 | - | Consulta estado antes de continuar. Verifica apagada, disponible y sin respuesta con tiempos acotados. |
| H10 | - | Confirma en el televisor modelo, región y disponibilidad de la aplicación oficial. Documenta versión o bloqueo. |
| H11 | H10 | Revisa política vigente en fuente oficial y registra fecha y alcance. Mantén el panel manual aislado de voz y herramientas. |
| H12 | H08–H10 | Usa el cliente oficial para transferir y regresar. Verifica destino audible en ambos sentidos y registra prueba física. |
| H13 | H09 | Prueba controles locales autorizados, verifica aplicación activa y maneja desconexión sin afirmar éxito. |

### I · Live

Explora `agent.py`, `audio/oyente_cola.py`, `audio/barge_in.py`, `audio/cola_tts.py`, `llm/stream_hablado.py`, `ui/orion/`, luego revisa `tests/test_oyente_cola.py`, `tests/test_barge_in.py`, `tests/test_stream_hablado.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| I01 | B08 | Define estados y transiciones de sesión. Simula salida durante escucha, generación y reproducción. |
| I02 | I01 | Propaga ID desde entrada hasta TTS. Inyecta respuesta tardía y descártala. |
| I03 | I02 | Alimenta ambos detectores con el mismo tramo. Comprueba deduplicación sin perder una segunda frase distinta. |
| I04 | I02 | Cancela generación y descarta fragmentos tardíos. Verifica que el turno siguiente permanece activo. |
| I05 | I03,I04 | Mide desde confirmación hasta última muestra audible, incluida cola. Prueba interrupciones repetidas. |
| I06 | I03 | Contrasta asentimiento breve con orden de parar. Verifica continuidad solo en el primer caso. |
| I07 | I06,F04 | Interrumpe con una corrección y valida el nuevo referente antes de actuar. |
| I08 | I05 | Registra avance confirmado de reproducción. Interrumpe a mitad de frase e inspecciona el contexto siguiente. |
| I09 | I02,G04 | Envía un encargo con ID y continúa el diálogo. Comprueba pausa de trabajo pesado y entrega posterior. |
| I10 | I01 | Evalúa a ciegas diálogos breves con hablantes locales. Registra ejemplos y criterio de preferencia. |
| I11 | I10 | Contrasta pronombres, citas y atribución de acciones en respuestas de varios turnos. |
| I12 | I05 | Mide tiempo a primera muestra variando segmentación. Prueba números, abreviaturas y cortes naturales. |
| I13 | I12 | Compara voces disponibles con frases fijas, escucha ciega y consumo concurrente. Conserva referencia. |
| I14 | I02 | Sincroniza el círculo con eventos del turno vigente. Prueba cancelación y eventos fuera de orden. |
| I15 | I01–I14 | Ejecuta 60 minutos con interrupciones, referencias y encargos. Registra bloqueos, memoria y pérdidas de contexto sin guardar conversaciones. |

### J · Capacidades avanzadas

Explora `core/memoria_larga.py`, `core/memoria_auto.py`, `llm/client.py`, `remoto/servidor.py`, `ui/tablero.py`, luego revisa `tests/test_memoria_larga.py`, `tests/test_memoria_auto.py`, `tests/test_remoto.py`.

| ID | Requiere | Procedimiento y comprobación |
|---|---|---|
| J01 | - | Define propietario, caducidad y alcance de cada tipo. Prueba aislamiento entre sesiones. |
| J02 | J01 | Añade metadatos y prueba recuerdos vencidos y antiguos sin procedencia conocida. |
| J03 | J02 | Edita un recuerdo en el tablero. Verifica persistencia, trazabilidad e invalidación de caché. |
| J04 | J02 | Compara aciertos entre los primeros resultados, latencia y RAM en consultas etiquetadas idénticas. |
| J05 | J04 | Activa el índice alternativo solo con mejora reproducible. Simula índice ausente y retorno a búsqueda local. |
| J06 | J03 | Distingue propuesta de preferencia confirmada. Prueba rechazo, contradicción y corrección. |
| J07 | - | Define contrato común con proveedor local por defecto. Simula indisponibilidad y verifica cero conexiones externas. |
| J08 | J07 | Verifica documentación oficial enlazada en J. Implementa adaptador inactivo con transporte falso y prueba errores, límites y tiempos de espera. |
| J09 | J07 | Simula llavero cerrado y clave ausente. Comprueba que configuración, errores y registros no contengan la clave. |
| J10 | J08,J09 | Habilita solo la consulta explícita del turno actual. Prueba frase citada, negativa y turno posterior con transporte falso. |
| J11 | J10 | Muestra contenido mínimo, permite omitir datos y cancelar. Comprueba el cuerpo exacto contra el aprobado antes de transmitir. |
| J12 | J10 | Aplica límites antes de enviar y registra uso agregado tras responder. Prueba presupuesto agotado y reinicio. |
| J13 | J11,J12 | Ejecuta sin claves y con red interceptada. Exige operación local completa y cero llamadas remotas implícitas. |
| J14 | - | Comprueba rutas presentes antes de recuperar funciones retiradas. Simula permiso denegado y captura puntual solicitada sin almacenamiento continuo. |
| J15 | J14 | Prueba texto accesible y OCR local en pantallas sintéticas. Evita cargar visión cuando basten. |
| J16 | J15 | Compara candidatos compatibles con las mismas pantallas autorizadas. Mide precisión, tiempo y memoria. |
| J17 | - | Conserva el acceso privado. Verifica instalación, actualización y caché sin contenido personal ni credenciales. |
| J18 | J17,D13,G06 | Sincroniza por ID y versión. Simula conflicto, desconexión y reenvío sin duplicar tareas ni efectos. |
| J19 | - | Agrupa errores depurados por causa. Comprueba que solo se generen propuestas revisables. |
| J20 | J19 | Prueba herramientas con entradas sintéticas, recursos limitados y sin efectos reales. Verifica aislamiento ante error. |
| J21 | J20 | Presenta cambios, pruebas, riesgos y reversión para revisión. Comprueba que rechazo o falta de aprobación impidan la incorporación. |

## Cierre y entrega

Verifica las puertas A, B y D y la sesión I15 por separado. Para la primera entrega demuestra reproducción sin interferencias, activación por nombre y Alt Gr, conservación de Superwhisper y persistencia de pendientes después de avisar y reiniciar. Deja constancia de la duración real de uso.

Para la aceptación final congela versiones y configuración. Ejecuta la prueba integrada de ocho horas del §14 con cargas representativas. Para cada indicador de esa tabla registra objetivo, resultado, método, evidencia y veredicto. Indica denominadores, tiempos de exposición y límites de las mediciones. Distingue la evaluación independiente de B de la prueba de estabilidad. Si algún indicador carece de evidencia, déjalo pendiente. Conserva el perfil anterior y las instrucciones de retorno.

---

## Referencia aprobada

Se conservan los objetivos y criterios técnicos por fase. El método y el orden se actualizaron tras la auditoría del 17 de diciembre de 2026.

## 1. Objetivo

Construir un asistente personal local, proactivo, conversacional y capaz de administrar tareas, supervisar el computador, interactuar con dispositivos domésticos y resolver encargos mientras el usuario continúa con sus actividades.

El proyecto se desarrollará mediante tareas pequeñas, independientes y verificables, diseñadas para que puedan ejecutarlas modelos como GPT Astra, Sonnet u otros agentes de programación con contextos limitados.

### Restricciones definitivas

- Arch Linux, Omarchy Quattro y Hyprland.
- Intel i5-12500H e Iris Xe.
- Objetivo de 6 GB de RAM habitual y 8 GB de máximo. Hasta 12 GB con beneficio medido y aprobado.
- Inferencia local predeterminada.
- DeepSeek exclusivamente bajo petición explícita.
- Sin grabación permanente de conversaciones.
- Autonomía de supervisión, investigación, diagnóstico y propuestas.
- Autorización previa para cambios sensibles, eliminaciones y modificaciones del servidor.
- Mantener la activación por nombre, Alt Gr y modo Live.
- Conservar Superwhisper en F9 y Alt + Espacio.
- Mantener todas las funcionalidades existentes que superen las pruebas.

## 2. Método de trabajo para agentes pequeños

La guía contiene las políticas y los procedimientos. En `docs/orion/TAREAS.md` actualiza el estado de R y de cada ficha vinculada sin borrar el resultado anterior. En `docs/orion/PROGRESO.md` añade evidencia usando la plantilla de relevo. En tareas grandes registra primero una prueba que reproduzca el problema y luego la integración que la corrige.

### Protocolo obligatorio para cada agente

1. Leer las instrucciones de AGENTS.md, CLAUDE.md y el progreso relevante.
2. Seleccionar la siguiente tarea cuyas dependencias estén completas.
3. Consultar `code-review-graph` antes de explorar relaciones.
4. Verificar el código real y las pruebas relacionadas.
5. Implementar una sola unidad funcional.
6. Ejecutar las pruebas específicas.
7. Ejecutar la suite completa antes de declarar terminada la tarea.
8. Revisar cambios y flujos afectados con el grafo.
9. Documentar resultados, métricas y limitaciones.
10. Continuar con la siguiente tarea disponible.

Cada tarea procurará modificar un máximo de tres archivos de implementación, además de sus pruebas. Las tareas mayores se dividirán cuando sea necesario.

Se conservarán todas las modificaciones locales existentes. No se realizarán commits ni se descargarán modelos grandes sin la autorización correspondiente.

---

## 3. Fase A — Estabilidad y calidad de audio

**Prioridad crítica.**

Resolver la estática antes de calibrar el reconocimiento de voz.

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| A01 | Inventariar dispositivos y rutas PipeWire | Informe reproducible de entradas, salidas y filtros |
| A02 | Registrar frecuencias, latencias y búferes efectivos | Diagnóstico disponible al iniciar |
| A03 | Contabilizar pérdidas y desbordamientos de audio | Simulación con errores detectados correctamente |
| A04 | Reproducir el fallo ALSA de forma controlada | Identificar la operación asociada o documentar que no se reproduce |
| A05 | Limitar mensajes repetitivos y tamaño de registros nuevos | Ningún registro nuevo crece indefinidamente |
| A06 | Crear prueba con Orión cerrado, abierto e inactivo | Medición comparable del ruido |
| A07 | Comparar captura con y sin cancelación de eco | Determinar si AEC introduce estática |
| A08 | Comparar captura nativa a 48 kHz y conversión a 16 kHz | Elegir configuración con menos pérdidas y ruido |
| A09 | Evaluar referencia de reproducción del sistema para AEC | Medir rechazo de música y vídeos |
| A10 | Separar el audio de entrada, síntesis y efectos | Ningún flujo interfiere con otro |
| A11 | Implementar recuperación controlada del dispositivo | Recuperación sin ciclos infinitos |
| A12 | Validar Spotify, YouTube, juegos y auriculares | Sesión de audio sin estática perceptible |

Durante A09 se estudiará el modo monitor de PipeWire y la referencia de la salida física. Se conservará una configuración de retorno y se evitará crear bucles de reproducción.

**Puerta de salida:** 60 minutos de reproducción continua con Orión activo, sin estática perceptible, fallos repetitivos ni pérdidas sostenidas.

---

## 4. Fase B — Activación y reconocimiento del hablante

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| B01 | Ampliar el socket con `ptt_iniciar` y `ptt_terminar` | Operaciones independientes e idempotentes |
| B02 | Conectar el inicio y final de grabación al socket | Mantener para hablar y soltar para enviar |
| B03 | Integrar Alt Gr mediante la configuración personal de Hyprland | Activación mediante pulsación prolongada |
| B04 | Conservar combinaciones internacionales de Alt Gr | Caracteres especiales funcionales |
| B05 | Verificar F9 y Alt + Espacio | Superwhisper sigue funcionando |
| B06 | Mantener activación por nombre | «Orión» funciona simultáneamente |
| B07 | Añadir «modo Live» y «modo habla» | Ambas expresiones activan conversación |
| B08 | Ampliar expresiones de salida | «Ya no quiero charlar» termina Live |
| B09 | Añadir cierre ordenado por voz | «Orión, ciérrate» ejecuta la salida |
| B10 | Revisar perfil de voz existente | Diagnóstico explícito de disponibilidad |
| B11 | Calibrar voz cercana, distante y baja | Umbral basado en grabaciones independientes |
| B12 | Evaluar música, vídeos y televisión como negativos | Medición de activaciones falsas por hora |
| B13 | Integrar verificación adicional tras despertar | Rechazo de voces ajenas antes de ejecutar órdenes |
| B14 | Añadir modo tolerante a voz baja | Recuperar intervenciones válidas sin aumentar activaciones falsas |

La verificación del hablante y el reconocimiento de palabras se evaluarán por separado. Una intervención dudosa podrá solicitar repetición sin ejecutar acciones.

**Puerta de salida:** al menos 95 % de reconocimiento del nombre a tres metros y un máximo de 0,5 activaciones falsas por hora en una evaluación independiente de ocho horas.

---

## 5. Fase C — Nemotron personalizado

**Esta fase debe preceder al entrenamiento de los modelos de interpretación.**

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| C01 | Auditar los 50 audios existentes | Referencias y metadatos comprobados |
| C02 | Separar entrenamiento, validación y evaluación independiente | Ningún audio compartido entre conjuntos |
| C03 | Completar las 150 frases pendientes | Corpus inicial de 200 grabaciones |
| C04 | Añadir frases espontáneas de español colombiano | Cobertura de muletillas y autocorrecciones |
| C05 | Incorporar nombres de aplicaciones, artistas y servicios | Conjunto de términos personales |
| C06 | Medir WER, nombres propios, números y negaciones | Línea base reproducible |
| C07 | Implementar tokenización compatible con Nemotron | Palabras personalizadas aceptadas por Sherpa |
| C08 | Comparar búsqueda greedy y beam de 2 y 4 caminos | Informe de precisión y latencia |
| C09 | Implementar vocabulario personal configurable | Mejora medida en palabras difíciles |
| C10 | Seleccionar vocabulario por contexto | Música, servidor, agenda y aplicaciones |
| C11 | Evaluar tamaños de bloque y cierre de reconocimiento | Menor espera sin regresión significativa |
| C12 | Comparar Nemotron contra Cohere Nano y Parakeet | Mismo corpus y condiciones |
| C13 | Crear corrección manual de transcripciones en el tablero | Correcciones persistentes y revisables |
| C14 | Estudiar una segunda transcripción selectiva | Beneficio medido en casos dudosos |
| C15 | Validar viabilidad de entrenamiento con NeMo | Prueba de exportación y compatibilidad |
| C16 | Entrenar un candidato personalizado si los datos lo justifican | Modelo separado y reversible |
| C17 | Comparar el candidato con el modelo original | Aprobación basada en conjunto independiente |

### Vocabulario inicial prioritario

```text
Orión
Jellyfin
Omarchy
Hyprland
Spotify
YouTube
Samsung
Kendrick Lamar
Bad Bunny
Shakira
Chrome
WhatsApp
RAM
CPU
Workspace
Servidor
```

El vocabulario crecerá mediante correcciones verificadas.

### Métricas

| Métrica | Meta |
|---|---:|
| WER inicial documentado | 8,60 % |
| Primera meta | ≤ 6 % |
| Meta avanzada | ≤ 4 % |
| Términos personalizados | ≥ 95 % |
| Fechas, cantidades y negaciones | ≥ 98 % |
| Latencia adicional por personalización | ≤ 150 ms |

---

## 6. Fase D — Agenda y recordatorios fiables

Esta fase puede avanzar independientemente de la recopilación de voz.

### D1. Corregir los problemas existentes

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| D01 | Crear pruebas con los errores de la última sesión | Tres creaciones incorrectas reproducidas |
| D02 | Exigir evidencia de intención de crear un recordatorio | Las tres frases dejan de activar la herramienta |
| D03 | Separar avisado y completado | Un aviso nunca completa la tarea |
| D04 | Mantener visibles los recordatorios vencidos | Aparecen en las consultas pendientes |
| D05 | Corregir el disparador «cuando vuelva a hablar» | Solo se activa después de aceptar voz válida |
| D06 | Conservar contexto de agenda | «¿Y mañana?» sigue consultando recordatorios |
| D07 | Proteger fechas, cifras y negaciones del reformulador | Ningún dato importante alterado |

### D2. Persistencia

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| D08 | Crear almacenamiento SQLite de agenda | Identificadores y estados persistentes |
| D09 | Crear importación idempotente del JSON | Los 17 registros históricos se conservan |
| D10 | Añadir revisión de históricos | Recuperación manual de tareas antiguas |
| D11 | Incorporar historial de cambios | Cada modificación queda registrada |
| D12 | Registrar entregas visuales y habladas por separado | Reinicios sin avisos duplicados |
| D13 | Recuperar vencimientos tras suspensión o reinicio | Ninguna tarea desaparece |

### D3. Funcionalidades

| ID | Tarea | Ejemplo de aceptación |
|---|---|---|
| D14 | Posponer recordatorios | «Avísame otra vez en diez minutos» |
| D15 | Cambiar fecha y hora | «Pásalo para el viernes» |
| D16 | Completar mediante contexto | «Ya lo hice» |
| D17 | Repetición diaria y semanal | «Todos los lunes» |
| D18 | Repetición mensual | «El cinco de cada mes» |
| D19 | Consulta por periodo | «¿Qué tengo esta semana?» |
| D20 | Consulta de atrasados | «¿Qué me falta por hacer?» |
| D21 | Recordatorios por aplicación | «Cuando abra Steam» |
| D22 | Resumen inicial configurable | Pendientes y agenda del día |
| D23 | Añadir vista de agenda al tablero | Edición, estado y vencimientos visibles |

### D4. Política de avisos definitiva

| Situación | Aviso visual | Aviso hablado |
|---|---|---|
| Trabajando normalmente | A la hora | A la hora |
| Escuchando música | A la hora | A la hora |
| Viendo un vídeo | A la hora | Cuando termine o se pause |
| Ausente | A la hora y resumen al volver | Al regresar |
| Conversando con Orión | A la hora | Al terminar el turno |
| Modo silencio explícito | A la hora | Al finalizar el silencio |
| Computador suspendido | Al reanudar | Al estar disponible |

Implementar la detección de vídeo mediante estado multimedia, aplicación activa y pantalla completa. Mantener separados los conceptos de presencia y disponibilidad para recibir voz.

Agrupar avisos acumulados y conservarlos hasta que se entreguen efectivamente.

**Puerta de salida:** pruebas con reloj simulado, reinicios, ausencia, reproducción multimedia, aplazamientos y recurrencia. Cero tareas completadas automáticamente por emitir un aviso.

---

## 7. Fase E — Laboratorio de modelos e inferencia

### E1. Infraestructura de evaluación

| ID | Tarea | Resultado esperado |
|---|---|---|
| E01 | Inventariar modelos instalados y benchmarks anteriores | Evitar descargas duplicadas |
| E02 | Crear catálogo de modelos y cuantizaciones | Tamaño, licencia, motor y procedencia |
| E03 | Construir corpus conversacional independiente | Español colombiano y contexto |
| E04 | Construir corpus de ejecución de herramientas | Acciones, argumentos y abstención |
| E05 | Incorporar casos negativos y órdenes ambiguas | Detección de acciones inventadas |
| E06 | Medir memoria, CPU y latencias completas | p50, p95 y consumo máximo |
| E07 | Crear comparador de respuestas a ciegas | Evaluación sin identificar el modelo |
| E08 | Automatizar informe comparativo | Clasificación por función y recursos |

### E2. Descargas propuestas

Cada descarga deberá verificar espacio disponible, licencia, formato, compatibilidad y hash cuando se publique. Las descargas superiores a 300 MB se agruparán para autorización por tanda.

| ID | Modelo | Propósito |
|---|---|---|
| E09 | LFM3-1.7B Q4_K_M | Primer candidato conversacional |
| E10 | Cohere Transcribe Nano | Competidor de STT para C12 |
| E11 | LFM3-1.7B QAD Q4_0 | Comparar cuantización |
| E12 | Nemotron Bolt E2B | Calidad conversacional y capacidades multimodales |
| E13 | Olala mini 7A1B | Planificación bajo demanda |
| E14 | Salamandra 7B FC | Evaluación de herramientas en español |
| E15 | Aion 2.3B | Resúmenes y memoria |
| E16 | Qwen3.5-2B Conversational | Naturalidad |
| E17 | ZONOS3-Mini | Calidad y velocidad de voz |

E12–E17 se ejecutarán únicamente cuando aporten una capacidad o mejora potencial que justifique el consumo.

### E3. Motores y optimización

| ID | Experimento |
|---|---|
| E18 | llama.cpp CPU con diferentes cantidades de hilos |
| E19 | Afinidad entre núcleos de rendimiento y eficiencia |
| E20 | llama.cpp Vulkan con descarga parcial y completa |
| E21 | llama.cpp SYCL para Iris Xe |
| E22 | OpenVINO GenAI en CPU e iGPU |
| E23 | Comparación Q4, Q5, Q6 e IQ compatibles |
| E24 | Caché KV y reutilización de prompts |
| E25 | Contextos de 2.048, 4.096 y 8.192 tokens |
| E26 | Decodificación especulativa cuando sea compatible |
| E27 | Competencia entre STT, TTS, conversación y trabajador |
| E28 | Selección automática de configuración por función |

### Criterio de selección

Primero se descartarán las configuraciones que incumplan los límites de memoria, estabilidad, autorización o ejecución correcta.

Las restantes recibirán una puntuación específica para cada función.

| Criterio | Conversación | Herramientas |
|---|---:|---:|
| Calidad y comprensión | 35 % | 15 % |
| Exactitud de acciones y argumentos | 10 % | 45 % |
| Latencia | 30 % | 20 % |
| Memoria | 15 % | 10 % |
| Estabilidad | 10 % | 10 % |

La elección final se realizará con el agente completo activo. Se conservará el modelo anterior cuando la mejora no sea reproducible.

---

## 8. Fase F — Comprensión y planificación

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| F01 | Separar conversación, consulta, orden y encargo | Clasificación verificable |
| F02 | Crear contexto de última intención | «¿Y mañana?» conserva el tema |
| F03 | Resolver referencias | «Ese», «el segundo», «lo anterior» |
| F04 | Detectar autocorrecciones | «El martes, perdón, el jueves» |
| F05 | Bloquear acciones mencionadas o negadas | Ningún efecto accidental |
| F06 | Priorizar información local del computador | Consultas de RAM permanecen locales |
| F07 | Validar herramientas disponibles | El modelo no inventa capacidades |
| F08 | Crear planes estructurados de acciones | Todos los pasos quedan identificados |
| F09 | Ejecutar pasos dependientes en orden | Verificación antes de continuar |
| F10 | Detectar órdenes parcialmente resueltas | Informar qué faltó |
| F11 | Permitir cancelación y corrección de planes | Sin repetir acciones completadas |
| F12 | Generar conjunto de entrenamiento actualizado | Datos de herramientas reales |
| F13 | Reentrenar FunctionGemma | Comparación independiente con el router previo |
| F14 | Añadir abstención y aclaración | Preguntar cuando la intención sea ambigua |

Ejemplo obligatorio de regresión:

> «Abre Spotify y YouTube, luego dime la hora y averigua qué programas están gastando más memoria».

El plan deberá identificar las cuatro peticiones y conservar el diagnóstico como encargo local.

---

## 9. Fase G — Orión autónomo y proactivo

### G1. Encargos

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| G01 | Ampliar la cola persistente existente | Identificadores y prioridades |
| G02 | Consultar todos los encargos | Estado individual y conjunto |
| G03 | Cancelar encargos | Cancelación persistente y segura |
| G04 | Pausar trabajo pesado durante una conversación | Menor competencia por recursos |
| G05 | Registrar resultados verificables | Evidencia de ejecución |
| G06 | Recuperar trabajos después de reiniciar | Sin efectos duplicados |
| G07 | Permitir encargos condicionados a eventos | «Cuando termine la descarga» |
| G08 | Entregar resultados según disponibilidad | Sin interrumpir vídeos |

### G2. Vigilancia e iniciativa

| ID | Monitor | Comportamiento |
|---|---|---|
| G09 | Batería | Avisar antes de agotarse |
| G10 | RAM | Detectar presión sostenida e identificar procesos |
| G11 | Almacenamiento | Advertir sobre espacio insuficiente |
| G12 | CPU | Detectar procesos con consumo anómalo sostenido |
| G13 | Red | Informar de pérdidas persistentes de conexión |
| G14 | Jellyfin | Consultar disponibilidad autorizada |
| G15 | Servicios domésticos | Comprobar estado mediante interfaces permitidas |
| G16 | Descargas y trabajos | Informar al finalizar |
| G17 | Agenda | Detectar tareas próximas y vencidas |
| G18 | Centro de avisos | Agrupar, priorizar y evitar repeticiones |

Los monitores utilizarán comprobaciones ligeras y umbrales configurables. El modelo solo se activará cuando sea necesario explicar una situación o elaborar una propuesta.

### Niveles de autonomía

| Acción | Autonomía |
|---|---|
| Consultar RAM, CPU y batería | Automática |
| Revisar encargos y agenda | Automática |
| Supervisar servicios autorizados | Automática |
| Investigar una anomalía mediante lectura local | Automática |
| Proponer cerrar un proceso | Automática |
| Cerrar un proceso | Requiere petición y autorización |
| Reiniciar Jellyfin | Confirmación explícita |
| Eliminar archivos | Confirmación explícita |
| Modificar el servidor | Confirmación explícita |
| Instalar herramientas o modificar el propio código | Aprobación previa |

---

## 10. Fase H — Computador, Spotify y casa

| ID | Tarea | Resultado esperado |
|---|---|---|
| H01 | Consultar espacios de trabajo de Hyprland | Estado actual |
| H02 | Cambiar de workspace | «Ve al escritorio tres» |
| H03 | Localizar aplicaciones abiertas | Evitar aperturas duplicadas |
| H04 | Mover y enfocar ventanas | Control de aplicaciones |
| H05 | Consultar aplicaciones multimedia activas | Detección de reproducción |
| H06 | Distinguir música y vídeo | Política de avisos correcta |
| H07 | Mejorar control general del volumen | Confirmación del nivel real |
| H08 | Comprobar Spotify Connect en la Samsung AU8000 | Televisor visible desde la app oficial |
| H09 | Validar encendido y disponibilidad del televisor | Estado confirmado antes de continuar |
| H10 | Comprobar disponibilidad de la aplicación oficial de Spotify en Tizen | Compatibilidad documentada |
| H11 | Evaluar panel manual independiente para Spotify | Cumplimiento de la política vigente |
| H12 | Verificar reproducción en TV y retorno al computador desde Spotify Connect | Prueba física documentada |
| H13 | Mejorar control local de YouTube y aplicaciones del televisor | Resultados comprobables |

No se conectará la Web API de Spotify al controlador conversacional mientras continúe vigente la restricción para asistentes de voz.

---

## 11. Fase I — Conversación Live

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| I01 | Crear controlador de sesión independiente | Separar escucha, pensamiento y reproducción |
| I02 | Asignar identificadores a intervenciones | Resultados asociados al turno correcto |
| I03 | Unificar escucha de cola e interrupciones | Una frase genera un único turno |
| I04 | Propagar cancelación al modelo | Descartar generaciones antiguas |
| I05 | Interrumpir reproducción inmediatamente | Corte en menos de 200 ms tras confirmación |
| I06 | Detectar señales de escucha | «Ajá» permite continuar |
| I07 | Detectar correcciones | Reformular en contexto |
| I08 | Conservar únicamente el contenido reproducido | Memoria coherente |
| I09 | Permitir encargos durante la charla | Trabajo y conversación simultáneos |
| I10 | Afinar el tono en español colombiano | Respuestas naturales y breves |
| I11 | Evitar repetir el discurso del usuario en primera persona | Identidad conversacional consistente |
| I12 | Reducir el primer fragmento de voz | Menor latencia percibida |
| I13 | Evaluar TTS alternativos | Calidad y velocidad comparables |
| I14 | Actualizar el círculo de Orión | Estados visuales sincronizados |
| I15 | Ejecutar conversación continua de una hora | Sin bloqueo ni pérdida de contexto operativo |

---

## 12. Fase J — Memoria, DeepSeek y capacidades avanzadas

### Memoria personal

- J01. Separar memoria conversacional, personal, episódica y operativa.
- J02. Añadir procedencia, fecha y vigencia de recuerdos.
- J03. Permitir correcciones y revisión desde el tablero.
- J04. Comparar FTS5 con embeddings locales especializados.
- J05. Incorporar recuperación semántica si existe una mejora medible.
- J06. Aprender preferencias confirmadas y rutinas habituales.

### DeepSeek opcional

- J07. Crear interfaz común de proveedores locales y remotos.
- J08. Integrar la [API oficial de DeepSeek](https://api-docs.deepseek.com/api/create-chat-completion/).
- J09. Guardar credenciales en el llavero del sistema.
- J10. Incorporar activación explícita mediante «consulta esto con DeepSeek».
- J11. Añadir vista previa de información sensible antes del envío.
- J12. Registrar consumo y establecer límites.
- J13. Confirmar funcionamiento completamente local sin credenciales.

DeepSeek permanecerá desactivado por defecto y nunca recibirá automáticamente el historial completo, las grabaciones de voz ni acceso directo a herramientas.

### Visión, celular y aprendizaje

- J14. Recuperar captura de pantalla únicamente bajo petición.
- J15. Añadir OCR y accesibilidad antes de cargar modelos visuales.
- J16. Comparar LFM3-VL-2B, Bolt y otros candidatos compatibles.
- J17. Evolucionar el portal privado actual a aplicación web instalable.
- J18. Sincronizar pendientes y encargos entre dispositivos.
- J19. Registrar fallos recurrentes y generar propuestas de mejora.
- J20. Probar nuevas herramientas en aislamiento.
- J21. Exigir revisión antes de incorporar código generado.

---

## 13. Orden de ejecución

Sigue la [hoja de ruta](#hoja-de-ruta) y las dependencias de cada ficha. Prioriza corregir los efectos incorrectos y conectar las capacidades ya desarrolladas. Si quedan verificaciones físicas pendientes, avanza en las unidades independientes y deja constancia de cada bloqueo. La secuencia de ID originales sirve para localizar requisitos.

## 14. Criterios finales de aceptación

| Indicador | Objetivo |
|---|---:|
| Estática perceptible durante reproducción | Ninguna |
| Activaciones falsas | ≤ 0,5/h |
| Acierto de activación a tres metros | ≥ 95 % |
| WER de la voz personal | ≤ 6 % |
| Reconocimiento de términos personalizados | ≥ 95 % |
| Acierto en órdenes independientes | ≥ 95 % |
| Avisos que completan tareas incorrectamente | 0 |
| Recordatorios perdidos tras reinicio | 0 |
| Acciones sensibles sin autorización | 0 |
| Peticiones locales enviadas accidentalmente a internet | 0 |
| Latencia mediana de órdenes sencillas | ≤ 1,2 s |
| Latencia mediana de conversación | ≤ 2 s |
| RAM habitual | ≤ 6 GB |
| RAM máxima objetivo | ≤ 8 GB |
| Prueba de estabilidad final | 8 horas |

Todas las cifras son objetivos pendientes de validación. El plan conserva los modelos actuales como referencia y permite retroceder individualmente cualquier cambio experimental.

La primera entrega deberá permitir mantener Orión abierto durante todo el día, escuchar contenido multimedia sin interferencias, activarlo mediante Alt Gr o por su nombre y confiar en que sus recordatorios permanecerán disponibles hasta completar las tareas.
