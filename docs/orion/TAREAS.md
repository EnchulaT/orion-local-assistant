# Estado de Orión 2.0

Consulta la [hoja de ruta y sus pruebas de salida](../../ORION-2.0-GUIA-DE-IMPLEMENTACION.md#hoja-de-ruta). Este es el único registro de estado. Las filas R agrupan trabajo sobre las fichas A–J. No las sumes al total original. Elige la primera elegible, conserva la evidencia anterior y sustituye el guion por el avance, bloqueo o enlace al resultado.

| ID | Alcance | Estado | Avance y evidencia |
|---|---|---|---|
| R01 | P0 · J20/J21 | verificada (no integrada) | 2026-12-17. `core/aislamiento.py` ahora exige bubblewrap (`--unshare-all`, sin red, `/usr`+código de solo lectura, `/tmp` y `/work` en tmpfs con tope, sin HOME ni secretos); el import corre dentro del sandbox; sin bwrap no se ejecuta nada (`sin_aislamiento`). J21: el `Informe` lleva la huella del código probado y `aislado`; `incorporar` rechaza informes de otro código o sin aislamiento real. Evidencia: [PROGRESO](PROGRESO.md#r01--aislamiento-seguro-de-herramientas). |
| R02 | P0 · G07/G16 | integrada y verificada (pruebas con archivos reales; falta prueba con descarga de navegador real) | 2026-12-17. `agregar_condicionado` inserta directo en `esperando` (una sola sentencia; prueba con 2 hilos, clave repetida y reinicio). El monitor da a cada descarga un ID estable (ruta+inodo); `CentroAvisos` tiene `suscriptores` y `crear(..., trabajos=cola)` publica éxito (libera solo ese encargo, una vez) y cancelación (cancela ese encargo); estancada solo avisa. `encargar` explica sin promesa si el monitor está apagado, no hay descargas o hay varias sin nombre. Evidencia: [PROGRESO](PROGRESO.md#r02--encargos-condicionados-y-descargas). |
| R03 | G02/G03 | integrada y verificada (voz y tablero; sin prueba de voz real) | 2026-12-17. `cancelar_detallado` (BEGIN IMMEDIATE) distingue detenido / descartado (ya corría) / terminado / ya cancelado; `resolver` por ID, «último» o único activo, y pregunta si hay varios; nuevos tools `cancelar_encargo` y `descartar_encargo` (permiso: voz verificada o pantalla); `estado_trabajos` ya no revienta con `esperando`/`cancelado`; botón y `POST /trabajo` en el tablero. Evidencia: [PROGRESO](PROGRESO.md#r03--consulta-y-cancelación-de-trabajos). |
| R04 | G05/G06/G08/G18 | integrada y verificada (recibo real de `ColaTTS` probado; falta oírlo con voz real) | 2026-12-17. `ColaTrabajos.entregar` usa `Aviso` con recibo: pendiente→enviando→entregado solo si el aviso sonó COMPLETO; cortado/fallo conserva el resultado y reintenta (`entrega_max`, espera); caída en «enviando» → entrega incierta y el aviso lo dice; resultado+entrega pendiente en la misma sentencia; encargo sin resultado = falló, no éxito. `CentroAvisos(con_recibo=True)`: el incidente solo pasa a activo cuando suena; reintentos y agotados. `ColaTTS` distingue completo de «cortado». Evidencia: [PROGRESO](PROGRESO.md#r04--entrega-con-recibo). |
| R05 | D03/D12–D16/D21/D23 | integrada y verificada (simulación; falta probarlo con ausencia/vídeo reales) | 2026-12-17. El evento «volviste»/«abriste la app» se guarda en el recordatorio (`entregas["regreso"|"app"]=pendiente`, SQLite) en cuanto ocurre y se entrega cuando la voz puede hablar: sobrevive a vídeo, silencio, fallo de TTS y reinicio, sin una segunda ausencia. «Eso» (`ultimos`) solo se fija cuando el aviso SONÓ. `rev` en la agenda: un recibo viejo no pisa una edición, aplazo o reprogramación. `completar_contexto`/`posponer`/`reprogramar` en REVERSIBLES. Evidencia: [PROGRESO](PROGRESO.md#r05--evento-de-regreso-y-recibos-de-recordatorios). |
| R06 | D07/D17/D18 | integrada y verificada (procesador real con modelo simulado; falta probarlo con el trabajador real) | 2026-12-17. La revisión con modelo recibía SIEMPRE `repetir=""` (`actual.repetir` no existe; el campo real es `repite`): ahora `repetir_de(repite)` da «», «diaria», «semanal» o «mensual:<día>» y entra al esquema (enum de un solo valor: el modelo no puede cambiar la serie). `agregar_siguiente` (SQLite en una transacción, JSON bajo candado) hace atómico comprobar+añadir la siguiente ocurrencia. Evidencia: [PROGRESO](PROGRESO.md#r06--series-y-revisión-con-modelo). |
| R07 | G04/E27 | integrada y medida (modelos reales del repo; falta una conversación real con un encargo real) | 2026-12-17. Un encargo/revisión ya iniciado cede ante la voz: `ColaTrabajos.paso_cedible` congela el llama-server del trabajador (SIGSTOP) cuando `ocupado()` o hay charla, lo suelta tras `liberar_tras_s` (RAM) y repite SOLO el paso de modelo en vuelo al volver (herramientas de solo lectura: ningún efecto se duplica); cancelación mientras cede; sin inanición (`pausa_max_s`, `retencion_max_s`). Medido con STT+TTS+charla reales: turnos de voz p50 6,11→3,33 s, p95 8,70→3,57 s, pérdidas 1→0; el encargo tarda +21 s. Evidencia: [PROGRESO](PROGRESO.md#r07--ceder-ante-la-voz-con-un-encargo-ya-iniciado). |
| R08 | F05/F07/G y privacidad | integrada y verificada con pruebas (falta repetir tras R09–R12 y probar con voz ajena/teléfono reales) | 2026-12-17. Puerta única `Permisos.autorizar` (existencia, esquema, alcance, origen, voz, internet) usada por `BotGUI.execute_action_and_get_result` (atajos, router, LLM, teléfono, multimedia); antes `core/validacion` solo lo usaban los planes. Atajos normalizan números; 70/70 llamadas del corpus y 60 atajos pasan. Hallazgo corregido: `es_mencion` no reconocía citas/relatos. Evidencia: [PROGRESO](PROGRESO.md#r08--puerta-única-de-efectos-y-privacidad). |
| R09 | F01–F07/F14 | integrada y verificada con pruebas (sin voz real; falta repetir R08 tras R10–R12) | 2026-12-17. Nuevo manejador `_turno_comprension` en `BotGUI.chat_and_respond` (antes de `mencion` y `atajo`): contexto de intención y seguimiento «¿y mañana?» (clima), referencias «el segundo/el último» sobre los recordatorios oídos, autocorrección que cambia solo el dato corregido, orden afirmada junto a una negada, abstención ante citas/negaciones y pregunta de aclaración antes de adivinar. Corpus E05: llamadas indebidas 2/24 → 0/24; atajos positivos 60/60 intactos. Corregidos dos fallos de F03/F05 al medir («prende la tele» pedía referente; «ya no quiero charlar» contaba como negación). Evidencia: [PROGRESO](PROGRESO.md#r09--comprensión-en-la-ruta-real-del-agente). |
| R10 | F08–F11 | integrada y verificada con pruebas (dobles en dispositivos; sin voz real; falta repetir R08 tras R11–R12) | 2026-12-17. `BotGUI._turno_plan` convierte una frase con ≥2 peticiones en un `Plan` y lo corre con `EjecucionPlan` por la ruta real: cada paso pasa por la puerta única de R08 (`PuertaPermisos` no concede nada; decide `Permisos.autorizar` al actuar), se verifica, un fallo bloquea solo a los dependientes, cancelar/barge-in deja lo hecho y anota lo pendiente, «mejor…» corrige solo lo pendiente sin repetir efectos, y se dice lo que faltó o no se entendió. La frase de §8 daba antes 2 acciones (YouTube y la hora se perdían); ahora son 4 pasos con el diagnóstico como `encargar`. Evidencia: [PROGRESO](PROGRESO.md#r10--planes-en-la-ejecución-múltiple-del-agente). |
| R11 | D/G/H | integrada y verificada con pruebas (señales simuladas; sin equipo real, sin D23 ni suspensión real) | 2026-12-17. Migración D09 comprobada contra la base real: 17 de 17, 155 campos iguales, mismo orden, JSON intacto. Las siete situaciones D4 probadas con reloj y señales simuladas; faltaba el modo silencio explícito (nadie podía pedirlo): `core/silencio.py` + `tools/silencio.py` («no me hables por una hora», «ya puedes hablar»; vuelve solo, tope 12 h) conectado a `Vigilante.disponible`. G09–G18 recorridos desde `centro_avisos.crear`: un aviso por incidente, recuperación, rearme, voz no disponible, recibo fallido. Fallo hallado y corregido: un aviso de batería (19 %) que escala a crítico (9 %) se descartaba porque la clave ya estaba anunciada. Evidencia: [PROGRESO](PROGRESO.md#r11--dgh-agenda-avisos-y-monitores). |
| R12 | J01–J03/J06/J07/J09/J14/J15/J17–J19 y C13 | integrada y verificada con pruebas, salvo J07 (implementada, sin integrar: no hay proveedor remoto que gobernar) y lo que exige navegador/celular reales | 2026-12-17. Se comprobó qué módulos tenían uso real: J06, J07, J09, J14/J15, J18 y J19 eran módulo + pruebas sin cablear. Ahora: J19 registra los fallos atrapados del agente, tools, router, vigilante y monitores; J09 avisa al arrancar de credenciales en la configuración (solo la ruta); J14/J15 tienen el tool `leer_pantalla` («qué dice la pantalla»: pide permiso cada vez, captura única, OCR antes de visión, sin permiso solo el título); J06 propone rutinas tras 3 días y las confirma/rechaza por voz (`tools/rutinas.py`); J18 expone `/sincronizar` en el portal y crea una sola vez pendientes/encargos; J02: lo que guarda el agente ya nace con procedencia (antes «desconocida»). Evidencia: [PROGRESO](PROGRESO.md#r12--memoria-preferencias-pantalla-sincronización-y-fallos-en-las-entradas-reales). |
| R13 | Aceptación integrada | integrada y verificada con pruebas (voz y celular simulados, agenda real en SQLite; sin equipo real) | 2026-12-17. `tests/test_aceptacion_integrada.py` recorre un día: recordatorio por voz que sobrevive a dos reinicios y suena una vez (el envío sin recibo se repite avisando «no sé si alcanzaste a oírme»; avisar no completa la tarea), silencio pedido por voz, ausencia y regreso, celular sin poder apagar, plan sin saltarse permisos, encargo a la cola y un tool que falla (el turno sigue y J19 lo registra depurado). R08 repetida (35 pruebas) y D4 comprobado tras R09–R12: sin regresiones. Evidencia: [PROGRESO](PROGRESO.md#r13--aceptación-integrada). |
| R14 | A09–A12 | en progreso: rutas de salida medidas y PipeWire revertido; faltan A09 acústico, A11 físico y A12 con tu oído ([PROGRESO](PROGRESO.md#r14--rutas-de-salida-medidas-con-pipewire-17-dic-2026-con-tu-autorización)) | 2026-12-17. Perfil funcional conservado: la configuración instalada y la del repositorio son idénticas, con `monitor.mode = false` (la versión con monitor rechazó 39/49 dB pero dejó sin voz a PortAudio por `pulse` y ya estaba revertida). 26 pruebas de bus, flujos y recuperación pasan (dispositivos simulados). No se avanzó más a propósito: comparar rutas de salida con reproducción real, retorno tras desconexión física y los 60 min con Spotify, YouTube, juegos y auriculares necesitan a la persona y un cambio en PipeWire. Detalle: [PROGRESO](PROGRESO.md#r14--audio-estado-y-bloqueo). |
| R15 | C01–C08 | verificada con el corpus real (200 principales + 30 espontáneas utilizables); queda una decisión tuya sobre la reserva | 2026-12-17. `auditar_corpus --perfil 50\|200` (el 200 se coteja con `orion.tsv`, `frases.txt` solo cubre las 50 primeras), manifiesto de particiones contrastado con la huella PCM de cada WAV y estrato espontáneo contado aparte. El manifiesto estaba desactualizado (50 de 200): se regeneró con `particionar_corpus --escribir` → 50 entrenamiento + 150 validación (una sesión). **Hallazgo:** la reserva repite el caso R09 «no apagues el computador» con el caso 200 del plan; no se tocó (decides tú). Evidencia: [PROGRESO](PROGRESO.md#r15--auditoría-del-corpus-de-50-y-de-200). |
| R16 | C09–C17 | pendiente | — |
| R17 | B01–B14 | pendiente | — |
| R18 | I01–I15 | pendiente | — |
| R19 | E09/E11/E16/E28 | en progreso: R19.a (viabilidad) hecha como investigación; R19.d (gestor de descargas fiable) implementada y verificada; R19.b: Gemma 4 E2B descargada y verificada; texto medido contra Tiny Aya, falta tu hoja a ciegas, la prueba conjunta y herramientas/trabajador ([PROGRESO](PROGRESO.md#r19b--gemma-4-e2b-texto-primero-17-dic-2026)) | 2026-12-17. Gemma 4 E2B/E4B IT QAT Q4_0 verificados en el repositorio oficial de Google (Apache 2.0, sin gating; E2B 3,35 GB, E4B 5,15 GB, proyectores 987/992 MB); `llama.cpp` `c1d3746` tiene la arquitectura, la plantilla `peg-gemma4` y el audio `gemma4a`, pero **no se ha cargado ningún GGUF**. Estimación (no medida): E2B cabe como sustituto de la charla; E4B solo condicional; 12B/26B/31B fuera de §1. No se descargó nada. Evidencia: [PROGRESO](PROGRESO.md#r19a--viabilidad-de-gemma-4-e2be4b-solo-investigación). R19.d: `core/descargador.py` (Range/206/Content-Range, servidor que ignora Range, SHA-256, flock, backoff, conexión medida, presupuesto diario, velocidad/ETA, prioridades, pausa) con 17 pruebas contra servidor HTTP local; `scripts/cola_descargas_r21.py` reescrito pero **sin lanzar**: sigue corriendo la instancia original (pid 611004) y no se toca. |
| R20 | F12/F13 | pendiente | — |
| R21 | J04/J05/J08/J10–J13/J16 y H14 opcional | en progreso: J08, J10–J13 integradas y verificadas con transporte simulado; J04 medido con EmbeddingGemma y BGE-M3; J05 integrada (EmbeddingGemma + retorno a FTS5) y verificada con simulados y modelo real, sin validar con el agente vivo; J16 medida (LFM3-VL-2B 9/10 frente a OCR 7/10), no integrada; H14 con puerto propio 8766 | 2026-12-17. `core/deepseek.py` + `_turno_deepseek` en el agente; apagado por defecto (`deepseek_activo`), clave solo en el llavero, un cuerpo mínimo (una pregunta) verificado por huella, límites diarios. 64 pruebas nuevas; **ninguna llamada real** (haría falta tu petición expresa y una clave). Evidencia: [PROGRESO](PROGRESO.md#r21--deepseek-j08-j10j13-con-transporte-simulado). Reabierta (auditoría 2, 2026-12-17): consentimiento DeepSeek estricto, modo sin internet global (`core/red.py`), descargas que terminan durante el apagado (`core/descargas.py`), puerto del panel de Spotify. Detalle en [PROGRESO](PROGRESO.md#auditoría-2-y-r21--j04j05j16-17-dic-2026). |
| R22 | Entrega | pendiente | — |

## Estados y fichas

Usa **pendiente**, **en progreso**, **bloqueada** (indica qué falta), **implementada** (módulo), **integrada** (ruta real), **verificada** (pruebas del recorrido), **validada** (criterio completo acreditado) o **descartada** (justificación y alternativa). **Reabierta** indica una corrección o comprobación señalada por la auditoría. **Cierre anterior** conserva la declaración previa sin certificarla de nuevo. Verifica su evidencia cuando sea dependencia. Los resultados anteriores siguen como antecedentes, incluso si una ficha volvió a abrirse.

### A01 — Inventariar dispositivos y rutas PipeWire

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Captura con wpctl status y pactl info la ruta predeterminada y con pactl list short sources los monitores. Dibuja entrada → filtros → consumidor y salida → dispositivo. Indica herramientas ausentes.
- Aceptación — Informe reproducible de entradas, salidas y filtros
- Resultado — Ver [inventario y comprobaciones](PROGRESO.md#a01--inventario-de-audio).

### A02 — Registrar frecuencias, latencias y búferes efectivos

- Estado — cierre anterior
- Dependencias — A01
- Procedimiento — Compara tasa solicitada con la negociada, frames, latencia y capacidad de cola. Marca desconocidos y comprueba el arranque sin micrófono.
- Aceptación — Diagnóstico disponible al iniciar
- Resultado — [Medición durante el arranque real y pruebas](PROGRESO.md#a02--diagnóstico-del-bus-al-arrancar).

### A03 — Contabilizar pérdidas y desbordamientos de audio

- Estado — cierre anterior
- Dependencias — A02
- Procedimiento — Inyecta status de desbordamiento y cola llena por separado en AudioBus._callback. Distingue pérdidas de entrada y descartes por suscriptor. Verifica muestras intactas y evita E/S en el callback.
- Aceptación — Simulación con errores detectados correctamente
- Resultado — [Contadores, simulación y prueba física](PROGRESO.md#a03--pérdidas-de-audio).

### A04 — Reproducir el fallo ALSA de forma controlada

- Estado — cierre anterior
- Dependencias — A03
- Procedimiento — Repite abrir, reproducir, cambiar salida y cerrar por separado. Correlaciona hora y operación con el error ALSA. Registra intentos sin fallo.
- Aceptación — Identificar la operación asociada o documentar que no se reproduce
- Resultado — [Evidencia de A04](PROGRESO.md#a04--reproducción-del-fallo-alsa).

### A05 — Limitar mensajes repetitivos y tamaño de registros nuevos

- Estado — cierre anterior
- Dependencias — A04
- Procedimiento — Agrupa mensajes por causa y rota registros nuevos. Fuerza una ráfaga y verifica límite, resumen y conservación de errores distintos.
- Aceptación — Ningún registro nuevo crece indefinidamente
- Resultado — [Evidencia de A05](PROGRESO.md#a05--límite-de-registros).

### A06 — Crear prueba con Orión cerrado, abierto e inactivo

- Estado — cierre anterior
- Dependencias — A03
- Procedimiento — Fija pista, volumen, ruta y duración. Compara cerrado, activo y en espera con RMS en pausas, picos, pérdidas por minuto y escucha humana.
- Aceptación — Medición comparable del ruido
- Resultado — [Evidencia de A06](PROGRESO.md#a06--ruido-durante-reproducción).

### A07 — Comparar captura con y sin cancelación de eco

- Estado — cierre anterior
- Dependencias — A06
- Procedimiento — Cambia solo AEC y repite A06. Guarda diferencias y devuelve el ajuste inicial.
- Aceptación — Determinar si AEC introduce estática
- Resultado — [Comparación con y sin AEC](PROGRESO.md#a07--captura-con-y-sin-cancelación-de-eco).

### A08 — Comparar captura nativa a 48 kHz y conversión a 16 kHz

- Estado — cierre anterior
- Dependencias — A06
- Procedimiento — Usa la misma señal a 48 kHz y remuestreada a 16 kHz. Verifica duración, continuidad entre bloques y carga.
- Aceptación — Elegir configuración con menos pérdidas y ruido
- Resultado — [Comparación 48 kHz frente a 16 kHz](PROGRESO.md#a08--captura-a-48-khz-frente-a-conversión-a-16-khz).

### A09 — Evaluar referencia de reproducción del sistema para AEC

- Estado — reabierta
- Dependencias — A07,A08
- Procedimiento — Contrasta monitor y referencia física sin reenviar la captura a la salida. Mide eco residual con música y vídeo, conserva voz cercana y revierte si hay realimentación.
- Aceptación — Medir rechazo de música y vídeos
- Resultado — [Sesión del 16-dic: la AEC actual no rechaza música ni vídeo](PROGRESO.md#a09--resultado-de-la-sesión). Contraste con monitor: rechazo 39,5 dB (música) y 49,3 dB (vídeo), voz conservada. Aplicarlo a la configuración instalada necesita tu OK.

### A10 — Separar el audio de entrada, síntesis y efectos

- Estado — reabierta
- Dependencias — A09
- Procedimiento — Traza propietarios y cierre de captura, TTS y efectos. Solapa los tres y verifica que parar uno conserva los demás.
- Aceptación — Ningún flujo interfiere con otro
- Resultado — [Propietarios y cierre de los tres flujos](PROGRESO.md#a10--propietarios-y-cierre-de-captura-síntesis-y-efectos), solapados en pruebas con dispositivos simulados.

### A11 — Implementar recuperación controlada del dispositivo

- Estado — reabierta
- Dependencias — A10
- Procedimiento — Simula desconexión, retorno y fallo persistente con stream_factory. Limita reintentos, aplica espera y prueba parada durante recuperación sin hilos duplicados.
- Aceptación — Recuperación sin ciclos infinitos
- Resultado — [Recuperación del micrófono con tope y espera](PROGRESO.md#a11--recuperación-controlada-del-micrófono), probada con dispositivo simulado; falta probarla desenchufando algo real (A12).

### A12 — Validar Spotify, YouTube, juegos y auriculares

- Estado — pendiente
- Dependencias — A11
- Procedimiento — Repite A06 por fuente y auriculares. Ejecuta la puerta A con registro de cortes y evaluación del oyente.
- Aceptación — Sesión de audio sin estática perceptible
- Resultado — Pendiente.

### B01 — Ampliar el socket con `ptt_iniciar` y `ptt_terminar`

- Estado — pendiente
- Dependencias — A12
- Procedimiento — Amplía los manejadores de ServidorControl conservando ptt. Usa un socket temporal para inicio doble, fin doble y fin sin inicio.
- Aceptación — Operaciones independientes e idempotentes
- Resultado — Pendiente.

### B02 — Conectar el inicio y final de grabación al socket

- Estado — pendiente
- Dependencias — B01
- Procedimiento — Despacha al hilo de interfaz. Separa los eventos del antirrebote de handle_ptt_toggle. Comprueba liberación rápida, captura única y cancelación.
- Aceptación — Mantener para hablar y soltar para enviar
- Resultado — Pendiente.

### B03 — Integrar Alt Gr mediante la configuración personal de Hyprland

- Estado — pendiente
- Dependencias — B02
- Procedimiento — Identifica teclas y enlaces personales efectivos. Ensaya pulsación breve, sostenida, repetición y liberación antes de aplicar un cambio autorizado y reversible.
- Aceptación — Activación mediante pulsación prolongada
- Resultado — Pendiente.

### B04 — Conservar combinaciones internacionales de Alt Gr

- Estado — pendiente
- Dependencias — B03
- Procedimiento — Cancela la espera de PTT ante una combinación. Prueba caracteres reales de la distribución y confirma cero envíos accidentales.
- Aceptación — Caracteres especiales funcionales
- Resultado — Pendiente.

### B05 — Verificar F9 y Alt + Espacio

- Estado — pendiente
- Dependencias — B04
- Procedimiento — Comprueba ambos atajos de Superwhisper con Orión abierto y cerrado. Verifica una sola activación por atajo.
- Aceptación — Superwhisper sigue funcionando
- Resultado — Pendiente.

### B06 — Mantener activación por nombre

- Estado — pendiente
- Dependencias — B02
- Procedimiento — Simula coincidencia entre nombre y tecla. Comprueba un solo turno y reanudación del detector.
- Aceptación — «Orión» funciona simultáneamente
- Resultado — Pendiente.

### B07 — Añadir «modo Live» y «modo habla»

- Estado — pendiente
- Dependencias — B06
- Procedimiento — Parametriza las dos entradas a Live y su repetición. Comprueba que citarlas en una pregunta no cambia el modo.
- Aceptación — Ambas expresiones activan conversación
- Resultado — Pendiente.

### B08 — Ampliar expresiones de salida

- Estado — pendiente
- Dependencias — B07
- Procedimiento — Prueba la frase de salida aprobada y variantes. Comprueba retorno a espera y que una negación ambigua no cierre la aplicación.
- Aceptación — «Ya no quiero charlar» termina Live
- Resultado — Pendiente.

### B09 — Añadir cierre ordenado por voz

- Estado — pendiente
- Dependencias — B08
- Procedimiento — Usa la ruta existente de apagado. Verifica liberación del socket, captura y trabajadores incluso al repetir la orden.
- Aceptación — «Orión, ciérrate» ejecuta la salida
- Resultado — Pendiente.

### B10 — Revisar perfil de voz existente

- Estado — pendiente
- Dependencias — A12
- Procedimiento — Inspecciona formato y disponibilidad sin volcar biometría. Prueba perfil ausente, corrupto y válido.
- Aceptación — Diagnóstico explícito de disponibilidad
- Resultado — Pendiente.

### B11 — Calibrar voz cercana, distante y baja

- Estado — pendiente
- Dependencias — B10
- Procedimiento — Separa sesiones de calibración y prueba con consentimiento. Mide aceptaciones y rechazos por distancia y nivel, fija umbral antes de evaluar.
- Aceptación — Umbral basado en grabaciones independientes
- Resultado — Pendiente.

### B12 — Evaluar música, vídeos y televisión como negativos

- Estado — pendiente
- Dependencias — B11
- Procedimiento — Reproduce negativos etiquetados. Cuenta falsos despertares por hora de exposición y separa fallos del detector y del verificador.
- Aceptación — Medición de activaciones falsas por hora
- Resultado — Pendiente.

### B13 — Integrar verificación adicional tras despertar

- Estado — pendiente
- Dependencias — B06,B12
- Procedimiento — Coloca la decisión antes de cualquier efecto, incluido usuario_hablo. Prueba persona ajena, usuario y resultado incierto con herramientas espía.
- Aceptación — Rechazo de voces ajenas antes de ejecutar órdenes
- Resultado — Pendiente.

### B14 — Añadir modo tolerante a voz baja

- Estado — pendiente
- Dependencias — B13
- Procedimiento — Compara voz baja con el mismo conjunto negativo. Congela configuración y valida la puerta B con sesiones nuevas.
- Aceptación — Recuperar intervenciones válidas sin aumentar activaciones falsas
- Resultado — Pendiente.

### C01 — Auditar los 50 audios existentes

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Cuenta archivos legibles, referencias, tasas, duración y duplicados. Informa discrepancias con los 50 previstos sin modificar originales.
- Aceptación — Referencias y metadatos comprobados
- Resultado — [Auditoría de los 50 WAV, referencias y plan Orión](PROGRESO.md#c01--auditar-los-50-audios-existentes).

### C02 — Separar entrenamiento, validación y evaluación independiente

- Estado — cierre anterior
- Dependencias — C01
- Procedimiento — Asigna grupos por sesión y huella a particiones estables. Haz fallar la validación si se repite contenido al agregar datos.
- Aceptación — Ningún audio compartido entre conjuntos
- Resultado — [Particiones estables por sesión y huella](PROGRESO.md#c02--particiones-estables-por-sesión-y-huella). Limitación: el corpus actual es una sola sesión, por lo que las 50 tomas quedan en entrenamiento y validación/evaluación esperan sesiones nuevas.

### C03 — Completar las 150 frases pendientes

- Estado — cierre anterior
- Dependencias — C02,A12
- Procedimiento — Solicita al usuario las tomas faltantes mediante el grabador existente. Reanuda por ID, revisa cada referencia y verifica el total real.
- Aceptación — Corpus inicial de 200 grabaciones
- Resultado — El usuario grabó las 150 tomas: 200 WAV legibles (16 kHz, mono, 594 s), 200 referencias en `corpus.csv`, 0 pendientes y la secuencia coincide con `orion.tsv` ([detalle](PROGRESO.md#c03--corpus-de-200-grabaciones)).

### C04 — Añadir frases espontáneas de español colombiano

- Estado — cierre anterior
- Dependencias — C02
- Procedimiento — Añade un estrato espontáneo con vacilaciones y correcciones reales. Conserva literal y normalización por separado.
- Aceptación — Cobertura de muletillas y autocorrecciones
- Resultado — [30 tomas espontáneas utilizables de 33 grabadas](PROGRESO.md#c04--habla-espontánea-revisada) (no se llegó a las 50 previstas por decisión del usuario). Muletillas y autocorrecciones abundan en todas.

### C05 — Incorporar nombres de aplicaciones, artistas y servicios

- Estado — cierre anterior
- Dependencias — C02
- Procedimiento — Etiqueta términos de la lista prioritaria y cuenta ejemplos por categoría y partición.
- Aceptación — Conjunto de términos personales
- Resultado — [Vocabulario de 16 términos y recuento por categoría y partición](PROGRESO.md#c05--términos-personales-por-categoría-y-partición). 12 términos aún no tienen ejemplos en las 50 tomas actuales.

### C06 — Medir WER, nombres propios, números y negaciones

- Estado — cierre anterior
- Dependencias — C03,C04,C05
- Procedimiento — Fija normalización y versión del motor. Mide en validación WER como (sustituciones + omisiones + inserciones) / palabras de referencia. Desglosa aciertos por categoría.
- Aceptación — Línea base reproducible
- Resultado — Línea base reproducible de Nemotron en validación: WER 6,4 %; nombres propios 87,5 %, números 97,5 %, negaciones 87,5 % ([detalle](PROGRESO.md#c06--medir-wer-nombres-propios-números-y-negaciones))

### C07 — Implementar tokenización compatible con Nemotron

- Estado — cierre anterior
- Dependencias — C06
- Procedimiento — Verifica tokens contra el vocabulario del modelo instalado. Ensaya acentos, espacios y términos desconocidos con Sherpa.
- Aceptación — Palabras personalizadas aceptadas por Sherpa
- Resultado — Los 16 términos personales se parten en piezas del vocabulario y sherpa los acepta con búsqueda beam ([detalle](PROGRESO.md#c07--tokenización-compatible-con-nemotron))

### C08 — Comparar búsqueda greedy y beam de 2 y 4 caminos

- Estado — cierre anterior
- Dependencias — C07
- Procedimiento — Compara las tres búsquedas con idéntico audio, hilos y calentamiento. Registra errores y latencia por frase.
- Aceptación — Informe de precisión y latencia
- Resultado — Beam no mejora el WER y es más lento: se mantiene la búsqueda voraz ([detalle](PROGRESO.md#c08--búsqueda-voraz-contra-beam-de-2-y-4-caminos))

### C09 — Implementar vocabulario personal configurable

- Estado — pendiente
- Dependencias — C08
- Procedimiento — Carga una lista opcional y prueba lista vacía, inválida y personalizada. Mide ganancias y falsas sustituciones fuera de lista.
- Aceptación — Mejora medida en palabras difíciles
- Resultado — Pendiente.

### C10 — Seleccionar vocabulario por contexto

- Estado — pendiente
- Dependencias — C09
- Procedimiento — Activa una lista por contexto. Cambia de dominio entre turnos y verifica que desaparezca el sesgo previo.
- Aceptación — Música, servidor, agenda y aplicaciones
- Resultado — Pendiente.

### C11 — Evaluar tamaños de bloque y cierre de reconocimiento

- Estado — pendiente
- Dependencias — C10
- Procedimiento — Varía bloque y detección de fin por separado. Mide tiempo desde fin de voz y palabras finales truncadas.
- Aceptación — Menor espera sin regresión significativa
- Resultado — Pendiente.

### C12 — Comparar Nemotron contra Cohere Nano y Parakeet

- Estado — pendiente
- Dependencias — C11,E10
- Procedimiento — Ejecuta los tres motores con las mismas particiones y condiciones. Indica incompatibilidades y reserva la evaluación final.
- Aceptación — Mismo corpus y condiciones
- Resultado — Pendiente.

### C13 — Crear corrección manual de transcripciones en el tablero

- Estado — cierre anterior
- Dependencias — C02
- Procedimiento — Vincula corrección a ID y versión en ui/tablero.py. Verifica edición y recarga sin incorporar automáticamente ejemplos de evaluación.
- Aceptación — Correcciones persistentes y revisables
- Resultado — Cada turno del tablero tiene ID y versión; se corrige con control de versiones y nada pasa al corpus de evaluación ([detalle](PROGRESO.md#c13--corrección-manual-de-transcripciones-en-el-tablero))

### C14 — Estudiar una segunda transcripción selectiva

- Estado — pendiente
- Dependencias — C12
- Procedimiento — Define el disparador con validación. Mide cuántas frases pasan de error a acierto y viceversa, incluido el coste total.
- Aceptación — Beneficio medido en casos dudosos
- Resultado — Pendiente.

### C15 — Validar viabilidad de entrenamiento con NeMo

- Estado — pendiente
- Dependencias — C12
- Procedimiento — Ensaya exportación mínima en entorno aislado y carga en el motor objetivo. Comprueba equivalencia de una muestra.
- Aceptación — Prueba de exportación y compatibilidad
- Resultado — Pendiente.

### C16 — Entrenar un candidato personalizado si los datos lo justifican

- Estado — pendiente
- Dependencias — C15
- Procedimiento — Si hay datos suficientes y mejora plausible, entrena fuera de la referencia. Guarda configuración, versión y vía de retorno.
- Aceptación — Modelo separado y reversible
- Resultado — Pendiente.

### C17 — Comparar el candidato con el modelo original

- Estado — pendiente
- Dependencias — C16
- Procedimiento — Congela candidato y original. Evalúa una vez sobre reserva independiente, aplica las metas C y prueba volver al original.
- Aceptación — Aprobación basada en conjunto independiente
- Resultado — Pendiente.

### D01 — Crear pruebas con los errores de la última sesión

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Busca los tres casos reales en evidencia local permitida. Anonimiza y reproduce cada alta con almacén temporal. Si faltan, distingue pruebas sintéticas y deja pendiente la reproducción real.
- Aceptación — Tres creaciones incorrectas reproducidas
- Resultado — [Tres altas reproducidas con almacén temporal](PROGRESO.md#d01--reproducir-altas-incorrectas-de-la-última-sesión).

### D02 — Exigir evidencia de intención de crear un recordatorio

- Estado — cierre anterior
- Dependencias — D01
- Procedimiento — Exige intención afirmativa antes de escribir desde cualquier ruta. Prueba los tres negativos, una cita y una petición válida con una sola alta.
- Aceptación — Las tres frases dejan de activar la herramienta
- Resultado — [Guarda de intención en atajo, router, modelo y handler](PROGRESO.md#d02--exigir-intención-antes-de-crear-recordatorios).

### D03 — Separar avisado y completado

- Estado — reabierta
- Dependencias — D02
- Procedimiento — Sigue las escrituras de avisado y hecho desde Vigilante hasta Almacen. Emite dos avisos y comprueba pendiente hasta completar explícitamente.
- Aceptación — Un aviso nunca completa la tarea
- Resultado — [El aviso marca solo `avisado` y exige completar aparte](PROGRESO.md#d03--separar-avisado-y-completado).

### D04 — Mantener visibles los recordatorios vencidos

- Estado — cierre anterior
- Dependencias — D03
- Procedimiento — Avanza el reloj al día siguiente. Comprueba pendientes, vencidos y exclusión de completados tras recarga.
- Aceptación — Aparecen en las consultas pendientes
- Resultado — [Vencidos, pendientes y completados tras cambiar de día](PROGRESO.md#d04--mantener-visibles-los-vencidos).

### D05 — Corregir el disparador «cuando vuelva a hablar»

- Estado — cierre anterior
- Dependencias — D03
- Procedimiento — Rastrea usuario_hablo desde agent.py. Mueve el disparador al turno aceptado y prueba silencio, rechazo, eco y voz válida.
- Aceptación — Solo se activa después de aceptar voz válida
- Resultado — [El disparador espera a la voz aceptada](PROGRESO.md#d05--mover-usuario_hablo-al-turno-aceptado).

### D06 — Conservar contexto de agenda

- Estado — cierre anterior
- Dependencias — D02
- Procedimiento — Conserva tema y periodo en la sesión. Prueba el seguimiento aprobado y un cambio de tema sin escrituras.
- Aceptación — «¿Y mañana?» sigue consultando recordatorios
- Resultado — [Seguimiento «¿Y mañana?» y limpieza al cambiar de tema](PROGRESO.md#d06--conservar-tema-y-periodo-de-la-agenda).

### D07 — Proteger fechas, cifras y negaciones del reformulador

- Estado — reabierta
- Dependencias — D02
- Procedimiento — Compara datos protegidos antes y después de reformular. Si cambian, conserva el original. Inyecta fechas, cifras y negaciones alteradas.
- Aceptación — Ningún dato importante alterado
- Resultado — [Comparación exacta de fechas, cifras y negaciones](PROGRESO.md#d07--proteger-fechas-cifras-y-negaciones-del-reformulador).

### D08 — Crear almacenamiento SQLite de agenda

- Estado — cierre anterior
- Dependencias — D03,D04
- Procedimiento — Define operaciones compatibles con Almacen, esquema versionado y transacciones. Ejecuta las mismas pruebas contra JSON temporal y SQLite temporal.
- Aceptación — Identificadores y estados persistentes
- Resultado — [Almacén SQLite con el mismo contrato que el JSON](PROGRESO.md#d08--almacenamiento-sqlite-de-agenda). Aún no está conectado al agente.

### D09 — Crear importación idempotente del JSON

- Estado — cierre anterior
- Dependencias — D08
- Procedimiento — Importa una copia en transacción con clave de origen estable. Repite, interrumpe y reintenta. Compara IDs, campos y estados uno a uno. Conserva el JSON intacto.
- Aceptación — Los 17 registros históricos se conservan
- Resultado — [Importación transaccional; 17 de 17 iguales en una copia](PROGRESO.md#d09--importación-idempotente-del-json). El agente usa SQLite desde su próximo arranque.

### D10 — Añadir revisión de históricos

- Estado — cierre anterior
- Dependencias — D09
- Procedimiento — Presenta históricos sin reactivarlos. Restaura uno seleccionado y verifica aislamiento frente a los demás.
- Aceptación — Recuperación manual de tareas antiguas
- Resultado — [Lista y restauración de completados](PROGRESO.md#d10--revisión-de-históricos) por `scripts/historicos_recordatorios.py`.

### D11 — Incorporar historial de cambios

- Estado — cierre anterior
- Dependencias — D09
- Procedimiento — Registra transición y motivo en la misma transacción. Fuerza rollback y comprueba que tampoco quede historial ficticio.
- Aceptación — Cada modificación queda registrada
- Resultado — [Historial en la misma transacción](PROGRESO.md#d11--historial-de-cambios) (almacén SQLite).

### D12 — Registrar entregas visuales y habladas por separado

- Estado — reabierta
- Dependencias — D11
- Procedimiento — Guarda estado por ocurrencia y canal. Simula fallo antes y después de confirmar entrega. Usa deduplicación y reconcilia envíos inciertos antes de repetir.
- Aceptación — Reinicios sin avisos duplicados
- Resultado — [Entrega por canal con recibo de la voz](PROGRESO.md#d12--entregas-visuales-y-habladas), probada en simulación; falta oírla y verla con el agente real.

### D13 — Recuperar vencimientos tras suspensión o reinicio

- Estado — reabierta
- Dependencias — D12
- Procedimiento — Simula suspensión cruzando varios plazos y dos reinicios. Agrupa lo pendiente y ejecuta D4 con señales simuladas.
- Aceptación — Ninguna tarea desaparece
- Resultado — [Avisos agrupados y señal de disponibilidad](PROGRESO.md#d13--recuperar-vencimientos), probado en simulación; la señal real de vídeo/silencio aún no existe.

### D14 — Posponer recordatorios

- Estado — reabierta
- Dependencias — D13
- Procedimiento — Pospón una ocurrencia identificada. Verifica que el plazo original deja de dispararse y el nuevo avisa una vez.
- Aceptación — «Avísame otra vez en diez minutos»
- Resultado — [Posponer el último aviso](PROGRESO.md#d14--posponer), probado en simulación.

### D15 — Cambiar fecha y hora

- Estado — reabierta
- Dependencias — D13
- Procedimiento — Resuelve fecha con reloj fijo y conserva campos no solicitados. Pregunta ante varios destinos.
- Aceptación — «Pásalo para el viernes»
- Resultado — [Cambiar fecha y hora](PROGRESO.md#d15--cambiar-fecha-y-hora), probado con reloj fijo.

### D16 — Completar mediante contexto

- Estado — reabierta
- Dependencias — D13
- Procedimiento — Vincula la respuesta al último referente inequívoco. Con dos candidatos exige aclaración y conserva ambos.
- Aceptación — «Ya lo hice»
- Resultado — [Completar por contexto](PROGRESO.md#d16--completar-por-contexto), probado en simulación.

### D17 — Repetición diaria y semanal

- Estado — reabierta
- Dependencias — D13
- Procedimiento — Genera la siguiente ocurrencia con identidad propia. Prueba cruces de semana y reinicio sin duplicados.
- Aceptación — «Todos los lunes»
- Resultado — [Repetición diaria y semanal](PROGRESO.md#d17--repetición-diaria-y-semanal), probada con reloj simulado.

### D18 — Repetición mensual

- Estado — reabierta
- Dependencias — D17
- Procedimiento — Define con el usuario la regla para días inexistentes si afecta al resultado. Prueba febrero bisiesto y cambio de año.
- Aceptación — «El cinco de cada mes»
- Resultado — [Repetición mensual con tope al último día](PROGRESO.md#d18--repetición-mensual), probada en febrero bisiesto y cambio de año.

### D19 — Consulta por periodo

- Estado — cierre anterior
- Dependencias — D04
- Procedimiento — Filtra por intervalos locales con inicio incluido y fin excluido. Prueba medianoche y límites semanales.
- Aceptación — «¿Qué tengo esta semana?»
- Resultado — [Consulta por periodo](PROGRESO.md#d19--consulta-por-periodo), probada con reloj fijo y reinicio.

### D20 — Consulta de atrasados

- Estado — cierre anterior
- Dependencias — D19
- Procedimiento — Consulta pendientes anteriores a ahora y separa los que vencen justo ahora. Repite tras reinicio.
- Aceptación — «¿Qué me falta por hacer?»
- Resultado — [Consulta de atrasados](PROGRESO.md#d20--consulta-de-atrasados), probada con reloj fijo y reinicio.

### D21 — Recordatorios por aplicación

- Estado — reabierta
- Dependencias — D13
- Procedimiento — Detecta transición de cerrada a abierta con proveedor simulado. Varias lecturas seguidas deben producir un solo aviso.
- Aceptación — «Cuando abra Steam»
- Resultado — [Disparo por transición de app](PROGRESO.md#d21--recordatorios-por-aplicación), probado con proveedor simulado.

### D22 — Resumen inicial configurable

- Estado — cierre anterior
- Dependencias — D13
- Procedimiento — Prueba resumen desactivado, primer arranque y segundo arranque del día con acumulados.
- Aceptación — Pendientes y agenda del día
- Resultado — [Resumen inicial](PROGRESO.md#d22--resumen-inicial-configurable), probado: desactivado, primer y segundo arranque.

### D23 — Añadir vista de agenda al tablero

- Estado — reabierta
- Dependencias — D14–D22
- Procedimiento — Conecta listado y edición al mismo almacén. Verifica actualización tras recarga, conflictos y las siete situaciones de D4. Repite con H06 cuando esté disponible.
- Aceptación — Edición, estado y vencimientos visibles
- Resultado — El tablero lista y edita la agenda sobre el mismo almacén, con estado, vencimiento y entrega por canal; las siete situaciones de D4 se verifican desde esa vista ([detalle](PROGRESO.md#d23--vista-de-agenda-en-el-tablero))

### E01 — Inventariar modelos instalados y benchmarks anteriores

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Lista artefactos locales y resultados en benchmarks/results. Identifica equivalencias por versión y huella antes de descargar.
- Aceptación — Evitar descargas duplicadas
- Resultado — [Inventario con SHA-256, variantes y resultados locales](PROGRESO.md#e01--inventario-de-modelos-y-resultados). 62 artefactos, 0 duplicados exactos, 3 grupos de variantes con huellas distintas.

### E02 — Crear catálogo de modelos y cuantizaciones

- Estado — cierre anterior
- Dependencias — E01
- Procedimiento — Registra formato, origen, licencia, cuantización, tamaño y motor. Señala datos no comprobados.
- Aceptación — Tamaño, licencia, motor y procedencia
- Resultado — [Catálogo de 40 artefactos con datos no comprobados marcados](PROGRESO.md#e02--catálogo-de-modelos-y-cuantizaciones). 6 licencias comprobadas localmente; 34 sin comprobar.

### E03 — Construir corpus conversacional independiente

- Estado — cierre anterior
- Dependencias — E01
- Procedimiento — Etiqueta diálogos independientes por tema y contexto. Separa ejemplos de ajuste y evaluación.
- Aceptación — Español colombiano y contexto
- Resultado — [24 diálogos es-CO en archivos separados de ajuste y evaluación](PROGRESO.md#e03--corpus-conversacional-independiente). 6 temas, 4 contextos, sin mensajes compartidos entre particiones.

### E04 — Construir corpus de ejecución de herramientas

- Estado — cierre anterior
- Dependencias — E01
- Procedimiento — Extrae esquemas de tools/registry.py. Define herramienta y argumentos esperados o abstención con ejecutores simulados.
- Aceptación — Acciones, argumentos y abstención
- Resultado — [Esquemas activos y 64 casos validados con ejecutor simulado](PROGRESO.md#e04--corpus-de-ejecución-de-herramientas). 52 herramientas, 58 llamadas y 6 abstenciones.

### E05 — Incorporar casos negativos y órdenes ambiguas

- Estado — cierre anterior
- Dependencias — E04
- Procedimiento — Añade citas, negaciones, ambigüedad y permisos denegados. Cuenta llamadas indebidas además de errores de argumentos.
- Aceptación — Detección de acciones inventadas
- Resultado — [24 abstenciones y evaluador de llamadas indebidas/argumentos](PROGRESO.md#e05--casos-negativos-y-órdenes-ambiguas). Citas, negaciones, ambigüedad y permisos denegados, 6 casos de cada tipo.

### E06 — Medir memoria, CPU y latencias completas

- Estado — cierre anterior
- Dependencias — E01
- Procedimiento — Instrumenta arranque frío y caliente, CPU, memoria del conjunto y latencias extremo a extremo. Reporta tamaño de muestra y percentiles.
- Aceptación — p50, p95 y consumo máximo
- Resultado — [Turno completo en frío y caliente](PROGRESO.md#e06--memoria-cpu-y-latencias-completas): p50, p95 y RSS máximo. No incluye fin de turno, audio de salida ni ventana.

### E07 — Crear comparador de respuestas a ciegas

- Estado — cierre anterior
- Dependencias — E03
- Procedimiento — Mezcla respuestas con semilla registrada. Guarda la clave aparte hasta cerrar puntuaciones y prueba reconstrucción.
- Aceptación — Evaluación sin identificar el modelo
- Resultado — [Comparador a ciegas con semilla](PROGRESO.md#e07--comparador-de-respuestas-a-ciegas). Aún no se ha puntuado ninguna comparación.

### E08 — Automatizar informe comparativo

- Estado — cierre anterior
- Dependencias — E05,E06,E07
- Procedimiento — Genera informe por función con la tabla E. Normaliza a una escala común con mayor puntuación para mejores resultados. Prueba descartes y empates.
- Aceptación — Clasificación por función y recursos
- Resultado — [Informe por función con los pesos de la fase E](PROGRESO.md#e08--informe-comparativo). Las notas de calidad y exactitud se suministran en el JSON de entrada.

### E09 — LFM3-1.7B Q4_K_M

- Estado — en progreso
- Dependencias — E02,E08
- Procedimiento — Verifica el artefacto exacto según E2 y ensaya conversación con la línea base local.
- Aceptación — Primer candidato conversacional
- Resultado — Descargado y verificado (SHA-256 oficial); frente a Bonsai 2B y Tiny Aya tiene el primer token más rápido y 25 tok/s; la calidad queda para la calificación a ciegas ([detalle](PROGRESO.md#e09--lfm317b-q4km))
- Resultado — Medido y calificado a ciegas: media 1,92/5 (Tiny Aya 2,67, Bonsai 1,75 en la misma hoja); sin candidato claro, pendiente de revisión por un modelo mayor ([notas](CALIFICACION-CHARLA.md))

### E10 — Cohere Transcribe Nano

- Estado — cierre anterior
- Dependencias — E02
- Procedimiento — Verifica formato de entrada e integración STT con una frase conocida antes de C12. Documenta si el artefacto no existe o es incompatible.
- Aceptación — Competidor de STT para C12
- Resultado — Existe, es compatible solo vía PyTorch+Transformers y supera a Nemotron en exactitud (4,5 % frente a 7,0 % de WER) pero tarda ~2 s tras hablar, así que sirve como segunda pasada, no como motor principal ([detalle](PROGRESO.md#e10--cohere-transcribe-nano))

### E11 — LFM3-1.7B QAD Q4_0

- Estado — en progreso
- Dependencias — E09
- Procedimiento — Repite E09 cambiando cuantización. Compara calidad, RAM y demora.
- Aceptación — Comparar cuantización
- Resultado — Descargado y verificado; la cuantización QAD Q4_0 no mejora la velocidad frente a Q4_K_M en CPU (primer token más lento), la calidad queda para la calificación a ciegas ([detalle](PROGRESO.md#e11--lfm317b-qad-q40))
- Resultado — Medido y calificado a ciegas: QAD Q4_0 2,33/5 frente a Q4_K_M 1,83; sin candidato claro, pendiente de revisión por un modelo mayor ([notas](CALIFICACION-CHARLA.md))

### E12 — Nemotron Bolt E2B

- Estado — descartada
- Dependencias — E08
- Procedimiento — Justifica primero el coste. Mide diálogo y capacidad visual por separado con datos de prueba.
- Aceptación — Calidad conversacional y capacidades multimodales
- Resultado — Omitida por falta de justificación: no aporta nada que hoy falte (la visión está retirada y la charla ya tiene candidatos) ([detalle](PROGRESO.md#e12--nemotron-bolt-e2b))

### E13 — Olala mini 7A1B

- Estado — descartada
- Dependencias — E08
- Procedimiento — Mide planes válidos, tiempo de carga bajo demanda y liberación posterior.
- Aceptación — Planificación bajo demanda
- Resultado — Omitida por falta de justificación: la planificación ya es determinista (F08) y un modelo de ese tamaño no cabe junto al resto sin evidencia de necesidad ([detalle](PROGRESO.md#e13--olala-mini-7a1b))

### E14 — Salamandra 7B FC

- Estado — descartada
- Dependencias — E08
- Procedimiento — Ejecuta E04 y E05 en español. Desglosa nombre, argumentos y abstención.
- Aceptación — Evaluación de herramientas en español
- Resultado — Omitida por falta de justificación: el router actual y los atajos eligen herramientas dentro del presupuesto de tiempo; un 7B no cabría en él ([detalle](PROGRESO.md#e14--salamandra-7b-fc))

### E15 — Aion 2.3B

- Estado — descartada
- Dependencias — E08
- Procedimiento — Compara resúmenes con hechos anotados y penaliza invenciones.
- Aceptación — Resúmenes y memoria
- Resultado — Omitida: solo hay cuantizaciones de terceros, cuya procedencia no se puede verificar según E2, y los resúmenes actuales no fallan por el modelo ([detalle](PROGRESO.md#e15--aion-23b))

### E16 — Qwen3.5-2B Conversational

- Estado — en progreso
- Dependencias — E08
- Procedimiento — Usa E07 y compara naturalidad y conservación de contexto.
- Aceptación — Naturalidad
- Resultado — Sin un artefacto «Conversational» propio en el índice, se evaluó el Qwen3.5-2B Q4_K_M que ya estaba instalado: más rápido que Tiny Aya y con respuestas cortas; la naturalidad queda para la calificación a ciegas ([detalle](PROGRESO.md#e16--qwen352b-conversational))
- Resultado — Medido y calificado a ciegas: Qwen3.5-2B 2,33/5 frente a Tiny Aya 2,00; sin candidato claro, pendiente de revisión por un modelo mayor ([notas](CALIFICACION-CHARLA.md))

### E17 — ZONOS3-Mini

- Estado — descartada
- Dependencias — E08
- Procedimiento — Usa frases idénticas y mide inteligibilidad, tiempo al primer audio y velocidad.
- Aceptación — Calidad y velocidad de voz
- Resultado — Omitida: no hay un problema de voz que justifique el consumo y el juicio de calidad de la voz es de oído ([detalle](PROGRESO.md#e17--zonos3mini))

### E18 — llama.cpp CPU con diferentes cantidades de hilos

- Estado — cierre anterior
- Dependencias — E06
- Procedimiento — Fija modelo y contexto. Barre cantidades de hilos con repeticiones y mide contención.
- Aceptación — Fija modelo y contexto. Barre cantidades de hilos con repeticiones y mide contención.
- Resultado — Con modelo y contexto fijos, 8–12 hilos dan el mejor primer token (0,38–0,43 s); con carga competidora 16 hilos empeora (0,81 s) ([detalle](PROGRESO.md#e18--hilos-de-llamacpp-en-cpu))

### E19 — Afinidad entre núcleos de rendimiento y eficiencia

- Estado — cierre anterior
- Dependencias — E18
- Procedimiento — Detecta topología real. Compara afinidad por proceso y predeterminada, restaura al terminar.
- Aceptación — Detecta topología real. Compara afinidad por proceso y predeterminada, restaura al terminar.
- Resultado — Fijar el servidor a los 8 núcleos de eficiencia da el mismo primer token que usar todos sin carga (0,41 s) y el mejor con carga (0,42 s frente a 0,65 s) ([detalle](PROGRESO.md#e19--afinidad-entre-núcleos-de-rendimiento-y-eficiencia))

### E20 — llama.cpp Vulkan con descarga parcial y completa

- Estado — cierre anterior
- Dependencias — E18
- Procedimiento — Verifica backend efectivo y capas transferidas a GPU. Compara parcial y total con CPU y RAM compartida.
- Aceptación — Verifica backend efectivo y capas transferidas a GPU. Compara parcial y total con CPU y RAM compartida.
- Resultado — Vulkan ve la Iris Xe; con todas las capas en GPU el primer token baja a 0,27 s (CPU 0,41 s) pero la generación cae de ~25 a ~16 tok/s ([detalle](PROGRESO.md#e20--llamacpp-vulkan-con-descarga-parcial-y-completa))

### E21 — llama.cpp SYCL para Iris Xe

- Estado — descartada
- Dependencias — E18
- Procedimiento — Comprueba soporte SYCL y dispositivo efectivo con la misma carga. Marca cualquier ejecución que vuelva a CPU.
- Aceptación — Comprueba soporte SYCL y dispositivo efectivo con la misma carga. Marca cualquier ejecución que vuelva a CPU.
- Resultado — Omitida: no hay oneAPI/SYCL instalado ni build SYCL de llama.cpp; instalarlo no estaba autorizado ([detalle](PROGRESO.md#e21--llamacpp-sycl-para-iris-xe))

### E22 — OpenVINO GenAI en CPU e iGPU

- Estado — descartada
- Dependencias — E18
- Procedimiento — Compara CPU e iGPU con exportación compatible. Registra conversión y comprueba fidelidad.
- Aceptación — Compara CPU e iGPU con exportación compatible. Registra conversión y comprueba fidelidad.
- Resultado — Omitida: OpenVINO GenAI no está instalado y su instalación y la conversión de modelos no estaban autorizadas ([detalle](PROGRESO.md#e22--openvino-genai-en-cpu-e-igpu))

### E23 — Comparación Q4, Q5, Q6 e IQ compatibles

- Estado — descartada
- Dependencias — E18
- Procedimiento — Mantén familia y corpus fijos. Anota cuantizaciones incompatibles y curva de calidad frente a memoria.
- Aceptación — Mantén familia y corpus fijos. Anota cuantizaciones incompatibles y curva de calidad frente a memoria.
- Resultado — Omitida: no hay otras cuantizaciones de la misma familia descargadas y bajarlas no estaba aprobado ([detalle](PROGRESO.md#e23--comparación-q4-q5-q6-e-iq-compatibles))

### E24 — Caché KV y reutilización de prompts

- Estado — cierre anterior
- Dependencias — E18
- Procedimiento — Mide prefijos iguales y distintos, aciertos y primera respuesta. Verifica aislamiento entre sesiones.
- Aceptación — Mide prefijos iguales y distintos, aciertos y primera respuesta. Verifica aislamiento entre sesiones.
- Resultado — El mismo prefijo responde en 0,23 s frente a 1,82 s con prefijo nuevo (8×) y no hay fuga entre sesiones ([detalle](PROGRESO.md#e24--caché-kv-y-reutilización-de-prompts))

### E25 — Contextos de 2.048, 4.096 y 8.192 tokens

- Estado — cierre anterior
- Dependencias — E18
- Procedimiento — Prueba los tres límites de contexto con entradas equivalentes y cercanas al límite. Registra truncamiento y pico.
- Aceptación — Prueba los tres límites de contexto con entradas equivalentes y cercanas al límite. Registra truncamiento y pico.
- Resultado — El contexto casi no cambia la RAM (0,16→0,24 GB) ni el primer token normal; lo que cuesta es llenarlo (5 s a 2k, 24 s a 8k) y lo que no cabe se rechaza ([detalle](PROGRESO.md#e25--contextos-de-2048-4096-y-8192-tokens))

### E26 — Decodificación especulativa cuando sea compatible

- Estado — cierre anterior
- Dependencias — E18
- Procedimiento — Comprueba compatibilidad del borrador. Compara tasa de aceptación, velocidad neta y memoria adicional.
- Aceptación — Comprueba compatibilidad del borrador. Compara tasa de aceptación, velocidad neta y memoria adicional.
- Resultado — Compatible (Qwen3.5-2B como borrador de Qwen3.5-4B) pero más lenta: 4,2 tok/s frente a 7,5, con 40 % de aceptación y +0,4 GB ([detalle](PROGRESO.md#e26--decodificación-especulativa-cuando-sea-compatible))

### E27 — Competencia entre STT, TTS, conversación y trabajador

- Estado — cierre anterior
- Dependencias — E18
- Procedimiento — Solapa transcripción, síntesis, chat y encargo. Mide pérdidas, p95 y pico conjunto.
- Aceptación — Solapa transcripción, síntesis, chat y encargo. Mide pérdidas, p95 y pico conjunto.
- Resultado — Con las cuatro funciones a la vez todas se vuelven de 2 a 8 veces más lentas y hay pérdidas; pico de RAM 2,23 GB ([detalle](PROGRESO.md#e27--competencia-entre-stt-tts-conversación-y-trabajador))

### E28 — Selección automática de configuración por función

- Estado — en progreso
- Dependencias — E08,E27
- Procedimiento — Aplica filtros y pesos E a resultados disponibles. Repite con Orión activo y verifica retorno al perfil previo ante fallo.
- Aceptación — Aplica filtros y pesos E a resultados disponibles. Repite con Orión activo y verifica retorno al perfil previo ante fallo.
- Resultado — Selector con los filtros y pesos de E08, repetible con la competencia de E27 y con retorno al perfil previo si falla la verificación; sin ejecutar aún sobre candidatos reales (faltan las notas de calidad a ciegas) ([detalle](PROGRESO.md#e28--selección-automática-de-configuración-por-función))
- Resultado — Selector listo y probado; la elección real de modelo de charla queda abierta por las notas bajas, pendiente de revisión por un modelo mayor ([notas](CALIFICACION-CHARLA.md))

### F01 — Separar conversación, consulta, orden y encargo

- Estado — implementada
- Dependencias — E04,E05
- Procedimiento — Crea matriz por clase con casos limítrofes y registra confusiones sin ejecutar efectos.
- Aceptación — Clasificación verificable
- Resultado — `core/comprension.clasificar` y matriz de confusión sobre 64 casos (16 por clase, 10 limítrofes) ([detalle](PROGRESO.md#f01--separar-conversación-consulta-orden-y-encargo))

### F02 — Crear contexto de última intención

- Estado — implementada
- Dependencias — F01
- Procedimiento — Guarda intención, entidades y alcance de sesión. Prueba continuidad, cambio de tema y reinicio.
- Aceptación — «¿Y mañana?» conserva el tema
- Resultado — `ContextoIntencion`: «¿Y mañana?» hereda tema, clase y lugar; un tema nuevo, el paso del tiempo o el reinicio lo vacían ([detalle](PROGRESO.md#f02--crear-contexto-de-última-intención))

### F03 — Resolver referencias

- Estado — implementada
- Dependencias — F02
- Procedimiento — Resuelve referencias sobre lista ordenada. Prueba índice inválido y dos referentes plausibles.
- Aceptación — «Ese», «el segundo», «lo anterior»
- Resultado — «ese», «el segundo» y «lo anterior» se resuelven sobre una lista ordenada, preguntando si hay duda ([detalle](PROGRESO.md#f03--resolver-referencias))

### F04 — Detectar autocorrecciones

- Estado — implementada
- Dependencias — F02
- Procedimiento — Sustituye solo el dato corregido. Prueba dos correcciones y conservación de los demás campos.
- Aceptación — «El martes, perdón, el jueves»
- Resultado — «El martes, perdón, el jueves» cambia solo el día; los demás campos se conservan ([detalle](PROGRESO.md#f04--detectar-autocorrecciones))

### F05 — Bloquear acciones mencionadas o negadas

- Estado — implementada
- Dependencias — F01
- Procedimiento — Evalúa polaridad por cláusula y prueba una orden positiva junto a una negada con espías.
- Aceptación — Ningún efecto accidental
- Resultado — La polaridad se evalúa por cláusula: solo las órdenes afirmadas pueden ejecutarse ([detalle](PROGRESO.md#f05--bloquear-acciones-mencionadas-o-negadas))

### F06 — Priorizar información local del computador

- Estado — cierre anterior
- Dependencias — F01
- Procedimiento — Resuelve métricas del equipo con proveedor local. Bloquea red en la prueba y verifica cero intentos.
- Aceptación — Consultas de RAM permanecen locales
- Resultado — Las métricas del equipo se resuelven con proveedor local y no abren la red ([detalle](PROGRESO.md#f06--priorizar-información-local-del-computador))

### F07 — Validar herramientas disponibles

- Estado — implementada
- Dependencias — F01
- Procedimiento — Comprueba herramienta, argumentos y autorización en el límite de ejecución. Rechaza nombres inventados y permisos vencidos.
- Aceptación — El modelo no inventa capacidades
- Resultado — `core/validacion` valida herramienta, argumentos y autorización en el límite de ejecución ([detalle](PROGRESO.md#f07--validar-herramientas-disponibles))

### F08 — Crear planes estructurados de acciones

- Estado — implementada
- Dependencias — F03–F07
- Procedimiento — Representa pasos con ID, argumentos, dependencias y estado. Exige cuatro pasos en el ejemplo F y rechaza ciclos.
- Aceptación — Todos los pasos quedan identificados
- Resultado — `core/planes.planear` convierte la frase de la guía en cuatro pasos identificados y rechaza ciclos ([detalle](PROGRESO.md#f08--crear-planes-estructurados-de-acciones))

### F09 — Ejecutar pasos dependientes en orden

- Estado — implementada
- Dependencias — F08
- Procedimiento — Ejecuta con dobles, valida resultados y bloquea dependientes tras fallo. Revalida permisos al actuar.
- Aceptación — Verificación antes de continuar
- Resultado — `planes.ejecutar_plan` verifica cada paso antes de continuar y bloquea dependientes tras un fallo ([detalle](PROGRESO.md#f09--ejecutar-pasos-dependientes-en-orden))

### F10 — Detectar órdenes parcialmente resueltas

- Estado — implementada
- Dependencias — F09
- Procedimiento — Inyecta un fallo parcial y contrasta el resumen con los efectos realmente observados.
- Aceptación — Informar qué faltó
- Resultado — `planes.resumir` contrasta el informe con los efectos observados y dice qué faltó ([detalle](PROGRESO.md#f10--detectar-órdenes-parcialmente-resueltas))

### F11 — Permitir cancelación y corrección de planes

- Estado — implementada
- Dependencias — F09
- Procedimiento — Cancela entre pasos y corrige los pendientes. Verifica una sola ejecución de cada efecto previo.
- Aceptación — Sin repetir acciones completadas
- Resultado — `EjecucionPlan` avanza un paso a la vez: se puede cancelar o corregir entre pasos sin repetir lo hecho ([detalle](PROGRESO.md#f11--permitir-cancelación-y-corrección-de-planes))

### F12 — Generar conjunto de entrenamiento actualizado

- Estado — pendiente
- Dependencias — C17,F07
- Procedimiento — Genera ejemplos desde el registro vigente y transcripciones verificadas. Excluye reserva, duplicados y datos sensibles.
- Aceptación — Datos de herramientas reales
- Resultado — Pendiente.

### F13 — Reentrenar FunctionGemma

- Estado — pendiente
- Dependencias — F12
- Procedimiento — Entrena candidato aislado y compara con el router previo en órdenes independientes. Conserva la versión anterior y su configuración.
- Aceptación — Comparación independiente con el router previo
- Resultado — Pendiente.

### F14 — Añadir abstención y aclaración

- Estado — implementada
- Dependencias — F10,F11
- Procedimiento — Prueba preguntas de aclaración y abstención sin efectos. Repite toda la regresión F con el router elegido.
- Aceptación — Preguntar cuando la intención sea ambigua
- Resultado — `aclaracion.decidir` elige entre ejecutar, aclarar, abstener o responder sin efectos; los 24 negativos de E05 quedan bien resueltos ([detalle](PROGRESO.md#f14--añadir-abstención-y-aclaración))

### G01 — Ampliar la cola persistente existente

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Reabre una cola de prueba anterior. Verifica conservación de IDs y orden estable al empatar prioridades.
- Aceptación — Identificadores y prioridades
- Resultado — [Prioridad e IDs estables en la cola](PROGRESO.md#g01--prioridades-en-la-cola-persistente).

### G02 — Consultar todos los encargos

- Estado — verificada (R03); reabierta solo para la prueba con voz real
- Dependencias — G01
- Procedimiento — Compara consulta por ID con listado completo en cola vacía, mixta y terminada.
- Aceptación — Estado individual y conjunto
- Resultado — [Consulta individual y conjunta](PROGRESO.md#g02--consultar-encargos).

### G03 — Cancelar encargos

- Estado — verificada (R03); reabierta solo para la prueba con voz real
- Dependencias — G01
- Procedimiento — Cancela antes y durante ejecución. Reabre y verifica que no se reactive ni se anuncie éxito ficticio.
- Aceptación — Cancelación persistente y segura
- Resultado — [Cancelación persistente](PROGRESO.md#g03--cancelar-encargos).

### G04 — Pausar trabajo pesado durante una conversación

- Estado — verificada (R07); reabierta solo para una conversación real
- Dependencias — G01
- Procedimiento — Simula inicio y fin de conversación. Mide carga y latencia antes y después de pausar y reanudar.
- Aceptación — Menor competencia por recursos
- Resultado — Los encargos pesados esperan mientras dura la charla; lo ligero sigue ([detalle](PROGRESO.md#g04--pausar-trabajo-pesado-durante-una-conversación))

### G05 — Registrar resultados verificables

- Estado — verificada (R04); reabierta solo para la prueba con voz real
- Dependencias — G01
- Procedimiento — Asocia resultado con ID y comprobante mínimo sin secretos. Prueba fallos y resultados incompletos.
- Aceptación — Evidencia de ejecución
- Resultado — Cada trabajo terminado guarda un comprobante sin secretos y verificable ([detalle](PROGRESO.md#g05--registrar-resultados-verificables))

### G06 — Recuperar trabajos después de reiniciar

- Estado — verificada (R04); reabierta solo para la prueba con voz real
- Dependencias — G03,G05
- Procedimiento — Interrumpe antes y después del efecto. Reconcilia estado externo antes de reintentar y retén casos inciertos.
- Aceptación — Sin efectos duplicados
- Resultado — Los trabajos interrumpidos se repiten solo si es seguro; los inciertos se retienen ([detalle](PROGRESO.md#g06--recuperar-trabajos-después-de-reiniciar))

### G07 — Permitir encargos condicionados a eventos

- Estado — reabierta
- Dependencias — G06
- Procedimiento — Persiste condición y evento consumido. Repite la notificación tras reinicio y exige un único trabajo.
- Aceptación — «Cuando termine la descarga»
- Resultado — Encargos que esperan un evento, con condición y evento consumido persistentes ([detalle](PROGRESO.md#g07--permitir-encargos-condicionados-a-eventos))

### G08 — Entregar resultados según disponibilidad

- Estado — verificada (R04); reabierta solo para la prueba con voz real
- Dependencias — G05,D12
- Procedimiento — Aplica D4 a resultados acumulados. Prueba vídeo, pausa y reanudación sin aviso doble.
- Aceptación — Sin interrumpir vídeos
- Resultado — Los resultados esperan durante un vídeo y salen juntos al pausar, sin aviso doble ([detalle](PROGRESO.md#g08--entregar-resultados-según-disponibilidad))

### G09 — Batería

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Simula descarga, conexión a corriente y equipo sin batería. Comprueba umbral y rearme.
- Aceptación — Avisar antes de agotarse
- Resultado — Avisa antes de agotarse (20 % y 10 %), una vez por nivel, y se rearma al conectar el cargador o subir 5 puntos ([detalle](PROGRESO.md#g09--batería))

### G10 — RAM

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Simula pico y presión sostenida. Identifica procesos y verifica que solo se proponga intervenir.
- Aceptación — Detectar presión sostenida e identificar procesos
- Resultado — `MonitorRAM` detecta presión sostenida, nombra procesos y solo propone ([detalle](PROGRESO.md#g10--ram))

### G11 — Almacenamiento

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Usa espacio libre por volumen y prueba cruce y recuperación del umbral sin borrar archivos.
- Aceptación — Advertir sobre espacio insuficiente
- Resultado — `MonitorDisco` avisa por volumen al cruzar el umbral y al recuperarse, sin borrar nada ([detalle](PROGRESO.md#g11--almacenamiento))

### G12 — CPU

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Inyecta carga sostenida y proceso desaparecido durante la lectura. Verifica aviso sin cierre.
- Aceptación — Detectar procesos con consumo anómalo sostenido
- Resultado — `MonitorCPU` detecta consumo sostenido por proceso, tolera procesos que desaparecen y no cierra nada ([detalle](PROGRESO.md#g12--cpu))

### G13 — Red

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Simula desconexiones transitorias, persistentes y recuperación sin generar tráfico de prueba no autorizado.
- Aceptación — Informar de pérdidas persistentes de conexión
- Resultado — `MonitorRed` informa de pérdidas persistentes y recuperación sin generar tráfico ([detalle](PROGRESO.md#g13--red))

### G14 — Jellyfin

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Usa comprobación de lectura autorizada. Distingue tiempo agotado, acceso denegado y servicio caído sin reiniciar.
- Aceptación — Consultar disponibilidad autorizada
- Resultado — Comprobación HTTP de solo lectura que distingue caído, tiempo agotado y acceso denegado ([detalle](PROGRESO.md#g14--jellyfin))

### G15 — Servicios domésticos

- Estado — cierre anterior
- Dependencias — G14
- Procedimiento — Prueba lista de servicios permitidos y rechazo fuera de lista con dobles.
- Aceptación — Comprobar estado mediante interfaces permitidas
- Resultado — Lista de servicios permitidos: se consulta lo que está en ella y se rechaza lo demás ([detalle](PROGRESO.md#g15--servicios-domésticos))

### G16 — Descargas y trabajos

- Estado — reabierta
- Dependencias — G07
- Procedimiento — Detecta transición a finalizado. Distingue error, cancelación y éxito sin anuncios repetidos.
- Aceptación — Informar al finalizar
- Resultado — `MonitorDescargas` distingue éxito, cancelación y estancamiento sin repetir anuncios; «avísame cuando termine la descarga» queda esperando el evento ([detalle](PROGRESO.md#g16--descargas-y-trabajos))

### G17 — Agenda

- Estado — cierre anterior
- Dependencias — D13
- Procedimiento — Lee próximas y vencidas con reloj simulado. Evita duplicar entregas del vigilante.
- Aceptación — Detectar tareas próximas y vencidas
- Resultado — `MonitorAgenda` detecta próximas y vencidas sin duplicar lo que entrega el vigilante ([detalle](PROGRESO.md#g17--agenda))

### G18 — Centro de avisos

- Estado — verificada (R04); reabierta solo para la prueba con voz real
- Dependencias — G08–G17
- Procedimiento — Agrupa por origen e incidente, prioriza y rearma al recuperarse. Verifica reposo sin llamadas al modelo y niveles de autonomía de G.
- Aceptación — Agrupar, priorizar y evitar repeticiones
- Resultado — `CentroAvisos` agrupa, prioriza, no repite y se rearma; en reposo no toca el modelo ([detalle](PROGRESO.md#g18--centro-de-avisos))

### H01 — Consultar espacios de trabajo de Hyprland

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Analiza respuesta simulada de hyprctl en JSON. Maneja sesión ausente y varios monitores.
- Aceptación — Estado actual
- Resultado — `core/hyprland.estado_espacios` lee espacios y monitores ([detalle](PROGRESO.md#h01--estado-de-espacios-de-trabajo))

### H02 — Cambiar de workspace

- Estado — cierre anterior
- Dependencias — H01
- Procedimiento — Valida destino y vuelve a consultar tras cambiar. Prueba destino activo y error.
- Aceptación — «Ve al escritorio tres»
- Resultado — «Ve al escritorio tres» cambia y verifica el espacio activo ([detalle](PROGRESO.md#h02--cambiar-de-espacio-de-trabajo))

### H03 — Localizar aplicaciones abiertas

- Estado — cierre anterior
- Dependencias — H01
- Procedimiento — Identifica ventanas por clase e ID. Maneja títulos cambiantes y varias instancias.
- Aceptación — Evitar aperturas duplicadas
- Resultado — Ventanas por clase y dirección; `abrir_app` no abre una segunda copia ([detalle](PROGRESO.md#h03--localizar-aplicaciones-abiertas))

### H04 — Mover y enfocar ventanas

- Estado — cierre anterior
- Dependencias — H03
- Procedimiento — Mueve o enfoca el ID seleccionado y verifica el resultado. Prueba cierre concurrente.
- Aceptación — Control de aplicaciones
- Resultado — Tools «enfoca X» y «mueve X al escritorio N» con verificación ([detalle](PROGRESO.md#h04--mover-y-enfocar-ventanas))

### H05 — Consultar aplicaciones multimedia activas

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Simula sesiones multimedia activas, pausadas, ausentes y simultáneas.
- Aceptación — Detección de reproducción
- Resultado — `core/multimedia.sesiones()` lista las sesiones MPRIS con su estado ([detalle](PROGRESO.md#h05--consultar-aplicaciones-multimedia-activas))

### H06 — Distinguir música y vídeo

- Estado — cierre anterior
- Dependencias — H05
- Procedimiento — Cruza reproducción, aplicación activa y pantalla completa. Prueba música con otra ventana maximizada, vídeo y pausa. Repite D4 y G08.
- Aceptación — Política de avisos correcta
- Resultado — `multimedia.situacion` cruza sesiones, ventana activa y pantalla completa; ya hay señal real de voz disponible ([detalle](PROGRESO.md#h06--distinguir-música-y-vídeo))

### H07 — Mejorar control general del volumen

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Lee volumen antes y después en la salida correcta. Prueba límites, silencio y cambio de dispositivo.
- Aceptación — Confirmación del nivel real
- Resultado — Volumen del PC con lectura antes/después, límites, silencio y cambio de salida ([detalle](PROGRESO.md#h07--mejorar-control-general-del-volumen))

### H08 — Comprobar Spotify Connect en la Samsung AU8000

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Comprueba visibilidad desde el cliente oficial con la AU8000 disponible. Anota dispositivo y resultado sin credenciales.
- Aceptación — Televisor visible desde la app oficial
- Resultado — La TV aparece en la lista de dispositivos del cliente oficial de Spotify mientras la app de Spotify está abierta en la TV ([detalle](PROGRESO.md#h08--comprobar-spotify-connect-en-la-samsung-au8000))

### H09 — Validar encendido y disponibilidad del televisor

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Consulta estado antes de continuar. Verifica apagada, disponible y sin respuesta con tiempos acotados.
- Aceptación — Estado confirmado antes de continuar
- Resultado — `estado_tv()` distingue encendida, apagada y sin respuesta con ~2 s de límite, y las órdenes lo consultan antes de continuar; medido en la TV real encendida y apagada ([detalle](PROGRESO.md#h09--validar-encendido-y-disponibilidad-del-televisor))

### H10 — Comprobar disponibilidad de la aplicación oficial de Spotify en Tizen

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Confirma en el televisor modelo, región y disponibilidad de la aplicación oficial. Documenta versión o bloqueo.
- Aceptación — Compatibilidad documentada
- Resultado — La app oficial de Spotify está instalada en la Samsung UN60AU8000KXZL (Tizen, región CO), versión 2.1.71 ([detalle](PROGRESO.md#h10--comprobar-disponibilidad-de-la-aplicación-oficial-de-spotify-en-tizen))

### H11 — Evaluar panel manual independiente para Spotify

- Estado — cierre anterior
- Dependencias — H10
- Procedimiento — Revisa política vigente en fuente oficial y registra fecha y alcance. Mantén el panel manual aislado de voz y herramientas.
- Aceptación — Cumplimiento de la política vigente
- Resultado — Un panel manual personal es compatible con la política vigente (nivel Personal, Premium); queda aislado de la voz y del modelo, y se implementa en H14 ([detalle](PROGRESO.md#h11--evaluar-panel-manual-independiente-para-spotify))

### H12 — Verificar reproducción en TV y retorno al computador desde Spotify Connect

- Estado — cierre anterior
- Dependencias — H08–H10
- Procedimiento — Usa el cliente oficial para transferir y regresar. Verifica destino audible en ambos sentidos y registra prueba física.
- Aceptación — Prueba física documentada
- Resultado — Transferencia al televisor y regreso al computador comprobadas con el cliente oficial; audible en ambos sentidos y confirmada por el audio del PC ([detalle](PROGRESO.md#h12--verificar-reproducción-en-tv-y-retorno-al-computador-desde-spotify-connect))

### H13 — Mejorar control local de YouTube y aplicaciones del televisor

- Estado — cierre anterior
- Dependencias — H09
- Procedimiento — Prueba controles locales autorizados, verifica aplicación activa y maneja desconexión sin afirmar éxito.
- Aceptación — Resultados comprobables
- Resultado — Pausa, reanudar, adelantar, retroceder, atrás e inicio por teclas locales, y «qué app está abierta»; comprobados en la TV real; nunca se afirma éxito que la TV no confirma ([detalle](PROGRESO.md#h13--mejorar-control-local-de-youtube-y-aplicaciones-del-televisor))

### H14 — Panel manual de Spotify con la Web API (credencial aislada del agente)

- Estado — implementada y verificada con transporte simulado; sin uso real (falta el Client ID del usuario)
- Dependencias — H11
- Procedimiento — El usuario (Premium) crea su propio Client ID en Spotify for Developers (nivel Personal) y guarda el token en un archivo que el agente no puede leer (permisos del sistema o bloqueo explícito en las reglas de Claude Code). El panel lo usa el usuario con clics; el agente solo escribe y prueba el código con respuestas simuladas, sin ver credenciales. El panel es solo manual (clics del usuario): no recibe órdenes de voz ni lo invoca el agente, porque la Developer Policy III.03 prohíbe asistentes y control por voz con la Web API; no comparte módulos, herramientas ni contexto con la voz ni con el LLM.
- Aceptación — El panel muestra dispositivos y transfiere la reproducción con credenciales que el agente nunca lee; una prueba comprueba que ningún módulo de voz ni de herramientas lo importa.
- Resultado — Hecha el 17 dic 2026 en `panel_spotify/` (ver PROGRESO, «H14»). Reglas vigentes y alcance en [H11](PROGRESO.md#h11--evaluar-panel-manual-independiente-para-spotify).

### I01 — Crear controlador de sesión independiente

- Estado — pendiente
- Dependencias — B08
- Procedimiento — Define estados y transiciones de sesión. Simula salida durante escucha, generación y reproducción.
- Aceptación — Separar escucha, pensamiento y reproducción
- Resultado — Pendiente.

### I02 — Asignar identificadores a intervenciones

- Estado — pendiente
- Dependencias — I01
- Procedimiento — Propaga ID desde entrada hasta TTS. Inyecta respuesta tardía y descártala.
- Aceptación — Resultados asociados al turno correcto
- Resultado — Pendiente.

### I03 — Unificar escucha de cola e interrupciones

- Estado — pendiente
- Dependencias — I02
- Procedimiento — Alimenta ambos detectores con el mismo tramo. Comprueba deduplicación sin perder una segunda frase distinta.
- Aceptación — Una frase genera un único turno
- Resultado — Pendiente.

### I04 — Propagar cancelación al modelo

- Estado — pendiente
- Dependencias — I02
- Procedimiento — Cancela generación y descarta fragmentos tardíos. Verifica que el turno siguiente permanece activo.
- Aceptación — Descartar generaciones antiguas
- Resultado — Pendiente.

### I05 — Interrumpir reproducción inmediatamente

- Estado — pendiente
- Dependencias — I03,I04
- Procedimiento — Mide desde confirmación hasta última muestra audible, incluida cola. Prueba interrupciones repetidas.
- Aceptación — Corte en menos de 200 ms tras confirmación
- Resultado — Pendiente.

### I06 — Detectar señales de escucha

- Estado — pendiente
- Dependencias — I03
- Procedimiento — Contrasta asentimiento breve con orden de parar. Verifica continuidad solo en el primer caso.
- Aceptación — «Ajá» permite continuar
- Resultado — Pendiente.

### I07 — Detectar correcciones

- Estado — pendiente
- Dependencias — I06,F04
- Procedimiento — Interrumpe con una corrección y valida el nuevo referente antes de actuar.
- Aceptación — Reformular en contexto
- Resultado — Pendiente.

### I08 — Conservar únicamente el contenido reproducido

- Estado — pendiente
- Dependencias — I05
- Procedimiento — Registra avance confirmado de reproducción. Interrumpe a mitad de frase e inspecciona el contexto siguiente.
- Aceptación — Memoria coherente
- Resultado — Pendiente.

### I09 — Permitir encargos durante la charla

- Estado — pendiente
- Dependencias — I02,G04
- Procedimiento — Envía un encargo con ID y continúa el diálogo. Comprueba pausa de trabajo pesado y entrega posterior.
- Aceptación — Trabajo y conversación simultáneos
- Resultado — Pendiente.

### I10 — Afinar el tono en español colombiano

- Estado — pendiente
- Dependencias — I01
- Procedimiento — Evalúa a ciegas diálogos breves con hablantes locales. Registra ejemplos y criterio de preferencia.
- Aceptación — Respuestas naturales y breves
- Resultado — Pendiente.

### I11 — Evitar repetir el discurso del usuario en primera persona

- Estado — pendiente
- Dependencias — I10
- Procedimiento — Contrasta pronombres, citas y atribución de acciones en respuestas de varios turnos.
- Aceptación — Identidad conversacional consistente
- Resultado — Pendiente.

### I12 — Reducir el primer fragmento de voz

- Estado — pendiente
- Dependencias — I05
- Procedimiento — Mide tiempo a primera muestra variando segmentación. Prueba números, abreviaturas y cortes naturales.
- Aceptación — Menor latencia percibida
- Resultado — Pendiente.

### I13 — Evaluar TTS alternativos

- Estado — pendiente
- Dependencias — I12
- Procedimiento — Compara voces disponibles con frases fijas, escucha ciega y consumo concurrente. Conserva referencia.
- Aceptación — Calidad y velocidad comparables
- Resultado — Pendiente.

### I14 — Actualizar el círculo de Orión

- Estado — pendiente
- Dependencias — I02
- Procedimiento — Sincroniza el círculo con eventos del turno vigente. Prueba cancelación y eventos fuera de orden.
- Aceptación — Estados visuales sincronizados
- Resultado — Pendiente.

### I15 — Ejecutar conversación continua de una hora

- Estado — pendiente
- Dependencias — I01–I14
- Procedimiento — Ejecuta 60 minutos con interrupciones, referencias y encargos. Registra bloqueos, memoria y pérdidas de contexto sin guardar conversaciones.
- Aceptación — Sin bloqueo ni pérdida de contexto operativo
- Resultado — Pendiente.

### J01 — Separar memoria conversacional, personal, episódica y operativa.

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Define propietario, caducidad y alcance de cada tipo. Prueba aislamiento entre sesiones.
- Aceptación — Define propietario, caducidad y alcance de cada tipo. Prueba aislamiento entre sesiones.
- Resultado — Cuatro tipos (conversacional, personal, episódica, operativa) con propietario, caducidad y alcance, aislados entre sesiones ([detalle](PROGRESO.md#j01--separar-tipos-de-memoria))

### J02 — Añadir procedencia, fecha y vigencia de recuerdos.

- Estado — cierre anterior
- Dependencias — J01
- Procedimiento — Añade metadatos y prueba recuerdos vencidos y antiguos sin procedencia conocida.
- Aceptación — Añade metadatos y prueba recuerdos vencidos y antiguos sin procedencia conocida.
- Resultado — Cada recuerdo lleva procedencia, fecha de creación y vigencia; los antiguos sin procedencia quedan «desconocida» con confianza baja ([detalle](PROGRESO.md#j02--añadir-procedencia-fecha-y-vigencia))

### J03 — Permitir correcciones y revisión desde el tablero.

- Estado — cierre anterior
- Dependencias — J02
- Procedimiento — Edita un recuerdo en el tablero. Verifica persistencia, trazabilidad e invalidación de caché.
- Aceptación — Edita un recuerdo en el tablero. Verifica persistencia, trazabilidad e invalidación de caché.
- Resultado — El tablero lista recuerdos y permite editarlos; cada cambio persiste, queda en el historial y sube un contador de versión ([detalle](PROGRESO.md#j03--permitir-correcciones-y-revisión-desde-el-tablero))

### J04 — Comparar FTS5 con embeddings locales especializados.

- Estado — en progreso: banco y referencia medidos; falta el candidato especializado (necesita descarga autorizada)
- Dependencias — J02
- Procedimiento — Compara aciertos entre los primeros resultados, latencia y RAM en consultas etiquetadas idénticas.
- Aceptación — Compara aciertos entre los primeros resultados, latencia y RAM en consultas etiquetadas idénticas.
- Resultado — `benchmarks/benchmark_recuperacion.py`: FTS5 30/30 literales y 1/30 paráfrasis a 0,3 ms; tres LLM usados como embeddings 0–10/30 en paráfrasis y 10–20/30 en literales a 1–5 s ([resultados](../../benchmarks/results/recuperacion.md), [detalle](PROGRESO.md#r21--j04j05-fts5-contra-embeddings))

### J05 — Incorporar recuperación semántica si existe una mejora medible.

- Estado — bloqueada por J04: ningún candidato supera a FTS5 de forma reproducible y aceptable; el índice alternativo no se activa
- Dependencias — J04
- Procedimiento — Activa el índice alternativo solo con mejora reproducible. Simula índice ausente y retorno a búsqueda local.
- Aceptación — Activa el índice alternativo solo con mejora reproducible. Simula índice ausente y retorno a búsqueda local.
- Resultado — Sin cambios en `memoria_larga.buscar` (sigue FTS5). Ver [detalle](PROGRESO.md#r21--j04j05-fts5-contra-embeddings)

### J06 — Aprender preferencias confirmadas y rutinas habituales.

- Estado — implementada
- Dependencias — J03
- Procedimiento — Distingue propuesta de preferencia confirmada. Prueba rechazo, contradicción y corrección.
- Aceptación — Distingue propuesta de preferencia confirmada. Prueba rechazo, contradicción y corrección.
- Resultado — `core/preferencias.py` separa propuesta de preferencia confirmada y maneja rechazo, contradicción y corrección ([detalle](PROGRESO.md#j06--aprender-preferencias-confirmadas-y-rutinas))

### J07 — Crear interfaz común de proveedores locales y remotos.

- Estado — implementada
- Dependencias — ninguna
- Procedimiento — Define contrato común con proveedor local por defecto. Simula indisponibilidad y verifica cero conexiones externas.
- Aceptación — Define contrato común con proveedor local por defecto. Simula indisponibilidad y verifica cero conexiones externas.
- Resultado — `core/proveedores.py`: contrato único con el local por defecto y remotos solo con permiso explícito ([detalle](PROGRESO.md#j07--interfaz-común-de-proveedores-locales-y-remotos))

### J08 — Integrar la [API oficial de DeepSeek](https://api-docs.deepseek.com/api/create-chat-completion/).

- Estado — integrada y verificada con transporte simulado (sin uso real)
- Dependencias — J07
- Procedimiento — Verifica documentación oficial enlazada en J. Implementa adaptador inactivo con transporte falso y prueba errores, límites y tiempos de espera.
- Aceptación — Verifica documentación oficial enlazada en J. Implementa adaptador inactivo con transporte falso y prueba errores, límites y tiempos de espera.
- Resultado — `core/deepseek.py` (`DeepSeek`, proveedor remoto de J07): endpoint `POST https://api.deepseek.com/chat/completions`, modelo `deepseek-flash`, documentación oficial revisada el 2026-12-17; transporte inyectable, errores y tiempos probados ([detalle](PROGRESO.md#r21--deepseek-j08-j10j13-con-transporte-simulado))

### J09 — Guardar credenciales en el llavero del sistema.

- Estado — implementada
- Dependencias — J07
- Procedimiento — Simula llavero cerrado y clave ausente. Comprueba que configuración, errores y registros no contengan la clave.
- Aceptación — Simula llavero cerrado y clave ausente. Comprueba que configuración, errores y registros no contengan la clave.
- Resultado — `core/llavero.py` guarda y lee claves con `secret-tool` sin exponerlas en argumentos, errores ni registros ([detalle](PROGRESO.md#j09--guardar-credenciales-en-el-llavero-del-sistema))

### J10 — Incorporar activación explícita mediante «consulta esto con DeepSeek».

- Estado — integrada y verificada con transporte simulado (sin uso real)
- Dependencias — J08,J09
- Procedimiento — Habilita solo la consulta explícita del turno actual. Prueba frase citada, negativa y turno posterior con transporte falso.
- Aceptación — Habilita solo la consulta explícita del turno actual. Prueba frase citada, negativa y turno posterior con transporte falso.
- Resultado — `deepseek.detectar` + `BotGUI._turno_deepseek`: solo «consulta esto con DeepSeek, …» al inicio del turno; cita, negativa y turno posterior no activan ([detalle](PROGRESO.md#r21--deepseek-j08-j10j13-con-transporte-simulado))

### J11 — Añadir vista previa de información sensible antes del envío.

- Estado — integrada y verificada con transporte simulado (sin uso real)
- Dependencias — J10
- Procedimiento — Muestra contenido mínimo, permite omitir datos y cancelar. Comprueba el cuerpo exacto contra el aprobado antes de transmitir.
- Aceptación — Muestra contenido mínimo, permite omitir datos y cancelar. Comprueba el cuerpo exacto contra el aprobado antes de transmitir.
- Resultado — `Propuesta`/`Aprobado`: vista previa, datos sensibles omitidos salvo «completo», cancelar y verificación SHA-256 del cuerpo exacto antes de transmitir ([detalle](PROGRESO.md#r21--deepseek-j08-j10j13-con-transporte-simulado))

### J12 — Registrar consumo y establecer límites.

- Estado — integrada y verificada con transporte simulado (sin uso real)
- Dependencias — J10
- Procedimiento — Aplica límites antes de enviar y registra uso agregado tras responder. Prueba presupuesto agotado y reinicio.
- Aceptación — Aplica límites antes de enviar y registra uso agregado tras responder. Prueba presupuesto agotado y reinicio.
- Resultado — `Presupuesto`: tope de consultas y tokens por día y por consulta antes de enviar, uso agregado después, sobrevive a reinicios ([detalle](PROGRESO.md#r21--deepseek-j08-j10j13-con-transporte-simulado))

### J13 — Confirmar funcionamiento completamente local sin credenciales.

- Estado — integrada y verificada con transporte simulado (sin uso real)
- Dependencias — J11,J12
- Procedimiento — Ejecuta sin claves y con red interceptada. Exige operación local completa y cero llamadas remotas implícitas.
- Aceptación — Ejecuta sin claves y con red interceptada. Exige operación local completa y cero llamadas remotas implícitas.
- Resultado — Pruebas con `socket.connect` y el llavero prohibidos: apagado y sin clave todo sigue local y no hay llamadas remotas ([detalle](PROGRESO.md#r21--deepseek-j08-j10j13-con-transporte-simulado))

### J14 — Recuperar captura de pantalla únicamente bajo petición.

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Comprueba rutas presentes antes de recuperar funciones retiradas. Simula permiso denegado y captura puntual solicitada sin almacenamiento continuo.
- Aceptación — Comprueba rutas presentes antes de recuperar funciones retiradas. Simula permiso denegado y captura puntual solicitada sin almacenamiento continuo.
- Resultado — `core/captura.capturar` toma una captura puntual en memoria, solo con permiso y sin guardar nada ([detalle](PROGRESO.md#j14--captura-de-pantalla-únicamente-bajo-petición))

### J15 — Añadir OCR y accesibilidad antes de cargar modelos visuales.

- Estado — implementada
- Dependencias — J14
- Procedimiento — Prueba texto accesible y OCR local en pantallas sintéticas. Evita cargar visión cuando basten.
- Aceptación — Prueba texto accesible y OCR local en pantallas sintéticas. Evita cargar visión cuando basten.
- Resultado — `core/pantalla.leer` prueba título de ventana y OCR local antes de pedir visión ([detalle](PROGRESO.md#j15--ocr-y-accesibilidad-antes-de-cargar-modelos-visuales))

### J16 — Comparar LFM3-VL-2B, Bolt y otros candidatos compatibles.

- Estado — pendiente
- Dependencias — J15
- Procedimiento — Compara candidatos compatibles con las mismas pantallas autorizadas. Mide precisión, tiempo y memoria.
- Aceptación — Compara candidatos compatibles con las mismas pantallas autorizadas. Mide precisión, tiempo y memoria.
- Resultado — Pendiente.

### J17 — Evolucionar el portal privado actual a aplicación web instalable.

- Estado — cierre anterior
- Dependencias — ninguna
- Procedimiento — Conserva el acceso privado. Verifica instalación, actualización y caché sin contenido personal ni credenciales.
- Aceptación — Conserva el acceso privado. Verifica instalación, actualización y caché sin contenido personal ni credenciales.
- Resultado — El portal del celular tiene manifiesto instalable, service worker acotado y actualización automática, con el mismo acceso privado ([detalle](PROGRESO.md#j17--portal-privado-como-aplicación-web-instalable))

### J18 — Sincronizar pendientes y encargos entre dispositivos.

- Estado — implementada
- Dependencias — J17,D13,G06
- Procedimiento — Sincroniza por ID y versión. Simula conflicto, desconexión y reenvío sin duplicar tareas ni efectos.
- Aceptación — Sincroniza por ID y versión. Simula conflicto, desconexión y reenvío sin duplicar tareas ni efectos.
- Resultado — `core/sincronizacion.py` sincroniza por ID y versión con reenvío idempotente y conflictos revisables ([detalle](PROGRESO.md#j18--sincronizar-pendientes-y-encargos-entre-dispositivos))

### J19 — Registrar fallos recurrentes y generar propuestas de mejora.

- Estado — implementada
- Dependencias — ninguna
- Procedimiento — Agrupa errores depurados por causa. Comprueba que solo se generen propuestas revisables.
- Aceptación — Agrupa errores depurados por causa. Comprueba que solo se generen propuestas revisables.
- Resultado — `core/fallos.py` agrupa fallos depurados por causa y genera solo propuestas pendientes de revisión ([detalle](PROGRESO.md#j19--registrar-fallos-recurrentes-y-proponer-mejoras))

### J20 — Probar nuevas herramientas en aislamiento.

- Estado — verificada (R01); falta integrar con el agente
- Dependencias — J19
- Procedimiento — Prueba herramientas con entradas sintéticas, recursos limitados y sin efectos reales. Verifica aislamiento ante error.
- Aceptación — Prueba herramientas con entradas sintéticas, recursos limitados y sin efectos reales. Verifica aislamiento ante error.
- Resultado — `core/aislamiento.probar` corre la herramienta en un proceso aparte con límites y sin efectos reales ([detalle](PROGRESO.md#j20--probar-nuevas-herramientas-en-aislamiento))

### J21 — Exigir revisión antes de incorporar código generado.

- Estado — verificada (R01); falta integrar con el agente
- Dependencias — J20
- Procedimiento — Presenta cambios, pruebas, riesgos y reversión para revisión. Comprueba que rechazo o falta de aprobación impidan la incorporación.
- Aceptación — Presenta cambios, pruebas, riesgos y reversión para revisión. Comprueba que rechazo o falta de aprobación impidan la incorporación.
- Resultado — `core/revision_codigo.py`: nada generado entra sin aprobación explícita, pruebas aisladas y destino permitido ([detalle](PROGRESO.md#j21--exigir-revisión-antes-de-incorporar-código-generado))
