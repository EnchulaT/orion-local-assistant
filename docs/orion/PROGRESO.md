# Progreso de Orión 2.0

> Historial cronológico. Las decisiones y próximos pasos antiguos pueden haber cambiado. Consulta la [guía vigente](../../ORION-2.0-GUIA-DE-IMPLEMENTACION.md) y el [estado por ID](TAREAS.md). Añade los relevos nuevos al final.

## A01 — Inventario de audio

Captura del 15 de diciembre de 2026, 20:20 (Bogotá), en la sesión local. PipeWire 1.6.12, WirePlumber y servidor de compatibilidad PulseAudio. La tarjeta ALSA es `alsa_card.pci-0000_00_1f.3`. Los números de nodo pueden cambiar tras un reinicio.

| Nodo en esta sesión | Nombre | Función | Formato anunciado por pactl | Estado |
|---|---|---|---|---|
| 65 | `alsa_input.pci-0000_00_1f.3.analog-stereo` | Entrada predeterminada | s32le, 2 canales, 48 kHz | IDLE |
| 64 | `alsa_output.pci-0000_00_1f.3.analog-stereo` | Salida predeterminada | s32le, 2 canales, 48 kHz | SUSPENDED |
| 35 | `bmo_ec_source` | Captura filtrada para aplicaciones | float32le, 2 canales, 48 kHz | SUSPENDED |
| 36 | `bmo_ec_sink` | Destino de reproducción del filtro | float32le, 2 canales, 48 kHz | SUSPENDED |
| 36 (monitor) | `bmo_ec_sink.monitor` | Monitor de la salida virtual | float32le, 2 canales, 48 kHz | SUSPENDED |
| 64 (monitor) | `alsa_output.pci-0000_00_1f.3.analog-stereo.monitor` | Monitor de la salida física | s32le, 2 canales, 48 kHz | SUSPENDED |

### Rutas

`pw-link -l` mostró ambos canales (FL y FR) entre el micrófono y el nodo 34, y entre el nodo 37 y la salida analógica. WirePlumber agrupó los nodos 34–37 en el filtro de cancelación de eco. La lista de flujos de aplicaciones estaba vacía.

```text
Entrada física → bmo_ec_capture (34) → cancelación de eco → bmo_ec_source (35)
Ruta prevista de captura: bmo_ec_source → pulse → AudioBus → activación / grabación y STT / interrupciones

Ruta prevista de salida: voz y efectos de Orión → pulse → bmo_ec_sink (36)
bmo_ec_sink → referencia del cancelador y reproducción → bmo_ec_playback (37) → salida física
```

La configuración efectiva antes del arranque tiene `aec_enabled=true` y ambos dispositivos en `null`. Al encontrar la fuente virtual, `aplicar_aec` selecciona el dispositivo `pulse` y fija `PULSE_SOURCE=bmo_ec_source` y `PULSE_SINK=bmo_ec_sink` para el proceso. La plantilla del filtro usa WebRTC con `monitor.mode=false`. El formato de los nodos describe el servidor. La negociación del flujo de Orión se medirá en A02. [Configuración de arranque](../../core/config.py) · [Filtro](../../config/pipewire/bmo-echo-cancel.conf) · [Bus](../../audio/bus.py) · [Salida](../../audio/fast_tts.py)

### Reproducción del inventario

Ejecutar en la sesión de escritorio del usuario. Las tres utilidades estaban disponibles. Dentro del entorno aislado se denegó el acceso al socket, por lo que la medición se hizo con acceso autorizado a la sesión.

```sh
wpctl status -n
pactl info
pactl list short sources
pactl list short sinks
pw-link -l
```

Contrastar los asteriscos de WirePlumber con la fuente y el destino predeterminados de PulseAudio. Buscar los monitores por el sufijo `.monitor` y verificar los enlaces del filtro por nombre y canal.

### Verificación y relevo

- Revisión de partida — `9d6fa3cdbe40d4908ffd2ed9c8edf570cbfd3ca5`. Ya había modificaciones, eliminaciones y archivos nuevos. Se inició el seguimiento.
- Pruebas específicas — `./venv/bin/python -m pytest tests/test_bus.py tests/test_cola_tts.py -q`: 14 aprobadas en la sesión local (3,81 s). Se interrumpió la ejecución aislada que seguía pendiente.
- Suite de partida — `./venv/bin/python -m pytest tests -q` en el entorno aislado dio 729 aprobadas y dos fallos por permisos de sockets en control local y HTTPS. Repetida con acceso a la sesión, dio **731 aprobadas**, dos advertencias y cero omitidas en 27,91 s.
- El inventario es de solo lectura. Para repetirlo basta con volver a consultar la sesión. Para retirar esta entrega se pueden revertir únicamente los tres documentos de seguimiento.

## A02 — Diagnóstico del bus al arrancar

Completada el 15 de diciembre de 2026 a las 20:33 (Bogotá), con el inventario A01 como referencia. Un arranque real con `./start_agent.sh` y el perfil de audio vigente produjo el diagnóstico en `logs/bmo-20261215-203233.log`, bajo el prefijo `[AudioBus]`.

| Medición | Resultado al abrir el micrófono |
|---|---|
| Frecuencia solicitada / informada por PortAudio | 16 000 / 16 000 Hz |
| Bloque solicitado / informado por el stream | 512 / 512 muestras mono (32 ms) |
| Latencia de entrada estimada por PortAudio | 64,00 ms |
| Formato entregado a los consumidores | 512 muestras por frame a 16 000 Hz |
| Capacidad de la cola de entrada | 200 bloques (6,4 s a este ritmo) |
| Capacidad del anillo de historial | 312 frames (9,984 s) |

Las capacidades indican cuánto audio cabe. La ocupación instantánea, la latencia acústica extremo a extremo y la frecuencia física exacta quedan sin medir. Los 48 kHz de A01 corresponden a los nodos de PipeWire. El diagnóstico de A02 lee los parámetros del stream de la aplicación.

- Cambio — `audio/bus.py` emite el diagnóstico una vez al abrir el stream, fuera del callback. Si la apertura falla, indica el motivo. Las claves de configuración y las capacidades del bus conservan sus valores.
- Pruebas — `./venv/bin/python -m pytest tests/test_bus.py -q`: 7 aprobadas, incluidos parámetros distintos de los solicitados, propiedades desconocidas y apertura fallida con micrófono simulado. Suite completa: 733 aprobadas, dos advertencias y cero omitidas en 21,05 s. Línea base A01: 731 aprobadas.
- Reversión — retirar la impresión de arranque, el ajuste del mensaje de error y la prueba parametrizada de A02, preservando los cambios anteriores en ambos archivos.
- Siguiente tarea — A03. Inyectar por separado un desbordamiento reportado por PortAudio y una cola de entrada llena, y distinguir esas pérdidas de los descartes de cada suscriptor.

## A03 — Pérdidas de audio

15 de diciembre de 2026. Con A02 verificada, se instrumentó el bus de captura. Los valores se acumulan durante la vida de cada instancia de AudioBus y el cierre normal emite los tres totales en una sola línea.

| Contador | Unidad y alcance |
|---|---|
| `bus.desbordamientos_entrada` | Callbacks en los que PortAudio indicó `input_overflow`. El controlador no especifica cuántas muestras se perdieron. |
| `bus.bloques_entrada_descartados` | Bloques nuevos que no cupieron en la cola de entrada. |
| `cola.descartados` | Frames antiguos retirados de esa suscripción para entregar un frame nuevo. |
| `bus.descartados` | Total de frames retirados de todas las suscripciones, incluidas las ya cerradas. |

**Prueba simulada.** Antes del cambio fallaron los cinco casos nuevos. Después pasaron las 15 pruebas de bus e interrupciones. Suite completa: 738 aprobadas, cero omitidas y dos advertencias en 20,72 s (línea base A02: 733 aprobadas). Se comprobó cada combinación de desbordamiento y cola llena, la copia íntegra de las muestras y la conservación de los bloques que ya estaban en cola. Con dos suscripciones y tres frames publicados, la lenta descartó dos y la rápida recibió los tres intactos. El callback actualiza contadores en memoria y conserva la política de entrega.

**Prueba física.** Un arranque de `./start_agent.sh` limitado a 30 s, incluido el tiempo de inicialización, abrió el micrófono a 16 kHz y emitió el resumen durante el cierre. Resultado en `logs/bmo-20261215-203946.log`: 0 avisos de desbordamiento, 0 bloques de entrada descartados y 0 frames descartados en suscripciones. La prueba de estabilidad prolongada corresponde a A12.

**Reversión.** Los cambios de A03 están en `audio/bus.py` y al final de `tests/test_bus.py`. Al retirarlos, conservar los de A02 y el trabajo anterior. Siguiente tarea elegible: A04, reproducir el fallo ALSA por operación.

## A04 — Reproducción del fallo ALSA

15 de diciembre, 20:47 (Bogotá). Los registros de sesiones anteriores incluían `alsa_snd_pcm_poll_descriptors_revents` y `self->capture.ready || self->playback.ready` en `pa_linux_alsa.c`. Dos archivos de sesión habían llegado a 4,4 y 3,7 GiB. Otro registro contenía un `snd_pcm_recover: underrun occurred`. Son firmas distintas.

Se hicieron tres ciclos con el filtro de eco de A01. En cada uno se abrió el micrófono mediante AudioBus y la salida mediante `audio.fast_tts.abridor_de_salida`. Se escribió medio segundo de seno de 330 Hz a 16 kHz (amplitud 100 en int16). Con `pactl move-sink-input` se movió exclusivamente el flujo de salida del proceso de prueba a la salida analógica y de vuelta a `bmo_ec_sink`, reproduciendo el tono después de cada traslado. Se drenó y cerró la salida y se detuvo el bus de entrada. El destino predeterminado del escritorio se conservó.

| Ciclo | Abrir | Reproducir | Trasladar a física / volver | Cerrar salida / captura | Errores ALSA |
|---|---|---|---|---|---:|
| 1 | 20:47:27.102 | 27.174 | 27.634 / 28.130 | 28.631 / 28.632 | 0 |
| 2 | 20:47:28.685 | 28.753 | 29.217 / 29.714 | 30.215 / 30.216 | 0 |
| 3 | 20:47:30.265 | 30.335 | 30.798 / 31.292 | 31.794 / 31.794 | 0 |

Las horas abreviadas indican segundos dentro de las 20:47. Se capturaron stdout y stderr juntos. Los tres cierres informaron cero en cada contador A03. El fallo histórico queda sin reproducir con esta secuencia.

## A05 — Límite de registros

El lanzador pasa la salida combinada de Orión por `core.registro_sesion`. Se conserva el primer mensaje ALSA de cada causa y se resumen las repeticiones al recibir datos tras cinco segundos o al llegar a EOF. Se mantiene visible cada causa distinta. El archivo activo rota a 4 MiB y conserva dos segmentos previos (12 MiB por flujo). Las sesiones y los procesos de inferencia nuevos reciben rutas propias. El límite se aplica a los registros de consola de Orión, Ollama iniciado por el lanzador y los servidores llama.cpp iniciados por Orión. Los históricos se conservan.

Se inyectaron 1.000 pares de errores ALSA intercalados y un fallo distinto. Aparecieron ambas causas, 999 repeticiones de cada una y el fallo distinto. Otra prueba escribió una línea de 25.003 bytes con límite de 1.000 bytes y verificó tamaño, rotación y salida completa a consola. Arranque real mediante `./start_agent.sh`, apertura del bus y cierre ordenado verificados en `logs/bmo-20261215-204831-28109.log`. El backend efectivo en este equipo fue llama.cpp. La rama de arranque de Ollama se comprobó sintácticamente.

## A06 — Ruido durante reproducción

Ejecutar `./venv/bin/python -m benchmarks.ruido_orion` desde la raíz con Orión cerrado. La prueba abrió Orión después de la primera tanda y lo cerró al terminar. Se midieron tres reproducciones de la misma pista de 8 s a 48 kHz, con ocho tonos de 440 Hz, amplitud 0,10, medio segundo de tono y medio de pausa. Salida analógica de A01 al 40 %, sin silencio y con el flujo de prueba al 100 %. Se capturó su monitor digital en memoria. En espera estaba activo el detector de voz. Para la carga se usó el mismo agente con inferencia local repetida sobre una frase sintética (ocho llamadas completadas). La precarga del modelo de charla terminó al inicio de la tanda en espera.

| Condición | RMS en pausas | Pico en pausas | Pico de la pista | Caídas / 8 s | Caídas/min |
|---|---:|---:|---:|---:|---:|
| Orión cerrado | 0 | 0 | 0,100 | 0 | 0 |
| Orión en espera | 0 | 0 | 0,100 | 0 | 0 |
| Orión bajo carga | 0,02185 | 0,100 | 0,100 | 3 | 22,5 |

Amplitudes en unidades digitales de escala completa. El análisis alinea la envolvente de cada captura con la referencia. Mide RMS y pico dentro de las pausas previstas y cuenta caídas contiguas de al menos una ventana de 10 ms por debajo del 10 % del RMS mediano en el interior de los tonos. La tasa por minuto es una normalización de ocho segundos. Un desplazamiento temporal de la reproducción también puede dejar señal dentro de una pausa prevista.

**Escucha física.** En la última tanda, bajo carga, la persona que escuchaba informó de dos episodios de estática tras dos pitidos. Las dos primeras tandas carecen de valoración auditiva explícita. Los contadores A03 de la captura del micrófono dieron cero en espera y bajo carga. Con una tanda por condición y sin sincronización de las observaciones humanas, la comparación documenta el síntoma y deja abierta su causa.

Pruebas del análisis: una señal desplazada con un corte de 50 ms produce exactamente un evento, las pausas normales quedan excluidas y una captura sin tono se rechaza. Para revertir A04–A06 se pueden retirar el ensayo, las pruebas, el escritor de registros y sus conexiones al lanzador y llama.cpp. La prueba de ruido no cambia la configuración de audio. Siguiente tarea elegible: A07, repetir A06 variando únicamente la cancelación de eco.

Validación de la entrega A04–A06: `./venv/bin/python -m pytest tests -q` dio 742 aprobadas, dos advertencias y cero omitidas en 19,58 s (línea base A03: 738 aprobadas). `bash -n start_agent.sh` y `git diff --check` pasaron.

## A07 — Captura con y sin cancelación de eco

15 de diciembre de 2026, 21:44–21:46 (Bogotá). Se repitió A06 con la misma pista de 8 s (ocho tonos de 440 Hz, amplitud 0,10), la misma salida analógica, el mismo flujo `pacat` al 100 % y la misma captura de su monitor; solo cambió la cancelación de eco. Se hicieron dos pasadas consecutivas: con `aec_enabled=true` (Orión abre `pulse` con `PULSE_SOURCE=bmo_ec_source`) y con `aec_enabled=false` (Orión usa los dispositivos predeterminados). El volumen del destino se fijó en 40 % antes de ambas pasadas y se restauró al 95 % que tenía al terminar. El usuario pausó el audio de Chrome para que no contaminara las pausas; el flujo de Chrome ya no aparecía durante las pasadas.

| Condición | AEC | RMS en pausas | Pico en pausas | Pico de la pista | Caídas / 8 s | Caídas/min | Inferencias locales |
|---|---|---:|---:|---:|---:|---:|---:|
| Orión cerrado | encendida | 0 | 0 | 0,100 | 0 | 0 | — |
| Orión en espera | encendida | 0 | 0 | 0,100 | 0 | 0 | — |
| Orión bajo carga | encendida | 0 | 0 | 0,100 | 0 | 0 | 9 |
| Orión cerrado | apagada | 0 | 0 | 0,100 | 0 | 0 | — |
| Orión en espera | apagada | 0 | 0 | 0,100 | 0 | 0 | — |
| Orión bajo carga | apagada | 0 | 0 | 0,100 | 0 | 0 | 3 |

En las seis pasadas el monitor de salida no mostró caídas ni ruido en las pausas; los contadores del bus fueron `[0 0 0]` en espera y bajo carga con ambas configuraciones y el cierre no informó desbordamientos ni descartes. Las cargas usaron el mismo `llama-server` local con la frase «Enumera los meses en español»; el número de inferencias completadas difiere (9 frente a 3) y no se controló el instante de arranque del modelo de charla en segundo plano, así que la carga no fue idéntica en número de repeticiones. Es una pasada por condición y por configuración (n = 1). La escucha humana fue parcial y no aportó un reporte concluyente de estática.

**Resultado.** Con estas condiciones, la cancelación de eco no introdujo estática ni caídas medibles en la salida: las métricas de A07 con AEC encendida y apagada fueron idénticas y nulas. La estática observada en A06 bajo carga (3 caídas, 22,5/min y RMS 0,02185 en pausas) no se reprodujo en ninguna de las dos configuraciones de A07; estos datos no permiten atribuirla a AEC. Queda pendiente repetir con más muestras y escucha completa si se quiere estimar su frecuencia.

**Cambios de apoyo.** Para repetir A06 sin tocar `config.json`, `benchmarks/ruido_orion.py` acepta `--sin-aec`: una copia de la configuración apaga solo `aec_enabled` en el proceso de la prueba. Las esperas de captura antes y después de la pista se ampliaron de 0,6/0,35 s a 1,5/1,0 s para evitar capturas incompletas cuando el equipo está cargado; el error de captura incompleta ahora incluye el número de muestras. `tests/test_ruido_orion.py` comprueba que el cambio de configuración solo apague AEC en una copia. La configuración inicial se devolvió: `config.json` sigue con `aec_enabled=true` y no se modificó `config.local.json`.

**Incidencia de registros.** En un intento previo, con Chrome reproduciendo audio, PortAudio/ALSA emitió una ráfaga de `Expression 'self->capture.ready || self->playback.ready' failed` y la prueba quedó detenida; el registro directo en `/tmp` creció más de 9 GiB, se detuvo el proceso y se eliminó el archivo. Las pasadas válidas se ejecutaron con la salida acotada por `core.registro_sesion` y no generaron resúmenes `[ALSA]`. Es la misma firma que investigó A04, ahora observada sin correlación de operación; se deja constancia para no atribuirla a AEC sin más evidencia.

**Pruebas y reversión.** `./venv/bin/python -m pytest tests/test_ruido_orion.py -q`: 3 aprobadas. Suite completa: 743 aprobadas, dos advertencias y cero omitidas en 22,76 s (línea base A06: 742 aprobadas). `git diff --check` sin errores. Para revertir A07 basta retirar `--sin-aec`, `config_con_aec`, las esperas ampliadas y la prueba nueva, conservando el resto de A06; las mediciones no cambiaron la configuración de audio del equipo. Siguiente tarea elegible: A08, comparar la misma señal a 48 kHz y remuestreada a 16 kHz verificando duración, continuidad entre bloques y carga.

## A08 — Captura a 48 kHz frente a conversión a 16 kHz

15 de diciembre de 2026, 21:53–21:56 (Bogotá). Se comparó la misma señal analítica (440 Hz a 0,3; 1000 Hz a 0,2; 3000 Hz a 0,1) en dos rutas del bus: bloques nativos de 1536 muestras a 48 kHz que el bus remuestrea con `AudioBus._remuestrear` (`resample_poly` por bloque) frente a bloques de 512 muestras ya a 16 kHz sin remuestreo en el bus (conversión realizada fuera, por PipeWire/Pulse). Reproducción: `./venv/bin/python -m benchmarks.remuestreo_orion --loopback`.

| Prueba sin micrófono (8 s) | 16 kHz directo | 48 kHz + remuestreo del bus |
|---|---:|---:|
| Muestras publicadas | 128 000 | 128 000 |
| Duración | 8,0 s | 8,0 s |
| SNR contra la señal de 16 kHz | error nulo | 37,63 dB |
| Error máximo | 0 | 0,1188 |
| Error RMS en bordes de frame | 0 | 0,02617 |
| Error RMS fuera de bordes | 0 | 0,000297 |
| Salto máximo en borde de frame | 0,2205 | 0,3157 (señal ideal: 0,2205) |
| CPU del bus para 8 s, una medida | 0,45 ms | 21,2 ms |

**Loopback real.** Con un sumidero nulo temporal de PipeWire (`module-null-sink`, cargado y descargado por la prueba) se reprodujo la señal de 8 s con 0,512 s de silencio a cada lado y se capturó su monitor: a 48 kHz nativo y a 16 kHz convertido por PipeWire.

| Prueba de loopback (9,024 s) | 48 kHz nativo | 16 kHz convertido | Captura 48 kHz + remuestreo del bus |
|---|---:|---:|---:|
| Muestras | 433 152 | 144 384 | 144 384 |
| Duración | 9,024 s | 9,024 s | 9,024 s |
| SNR contra la referencia | error nulo | 66,55 dB | 37,63 dB |
| Error máximo | 0 | 0,02801 | 0,1188 |
| Salto máximo en borde de frame | 0,0816 (1536) | 0,2205 (512) | 0,3157 (512) |
| Error RMS en bordes | 0 | 0,000881 | 0,02464 |
| Error RMS fuera de bordes | 0 | 0,000012 | 0,000272 |

En este equipo `sounddevice.check_input_settings` acepta 16 000 y 48 000 Hz en el dispositivo `pulse` con `PULSE_SOURCE=bmo_ec_source`; `AudioBus._elegir_tasa` elige 16 000 Hz (A02 midió efectivos 16 000 Hz) y deja `input_sample_rate=44100` solo como preferencia de respaldo si 16 kHz no estuviera soportado.

**Decisión.** Se conserva la configuración actual: capturar en la tasa de 16 kHz negociada con PipeWire/Pulse y no forzar 48 kHz con el remuestreo por bloques del bus. La ruta de 16 kHz tuvo duración exacta, error nulo en el bus y 66,55 dB de SNR en la conversión real de PipeWire, sin saltos en bordes de frame; la ruta de 48 kHz del bus introdujo artefactos en cada borde de bloque (37,63 dB) y unas 47 veces más CPU de remuestreo, aunque ambas cargas son pequeñas. No se modificó código de producción ni la configuración. Si en otro dispositivo faltara 16 kHz, el remuestreo por bloques del bus es el camino de respaldo y arrastra esa limitación; queda documentado por si se quiere hacer continuo en otra tarea.

**Archivos y reversión.** Se añadieron `benchmarks/remuestreo_orion.py` (comparación sintética y loopback opcional; el sumidero temporal se descarga siempre) y `tests/test_remuestreo_orion.py`. Para revertir A08 se retiran esos dos archivos; no se tocaron `config.json`, `config.local.json` ni el audio del usuario. Pruebas: `./venv/bin/python -m pytest tests/test_remuestreo_orion.py -q`: 2 aprobadas. Suite completa: 745 aprobadas, dos advertencias y cero omitidas en 20,19 s (línea base A07: 743 aprobadas). `git diff --check` sin errores. Siguiente tarea elegible: A09, contrastar la referencia de reproducción del sistema (monitor frente a salida física) midiendo eco residual con música y vídeo y conservando voz cercana.

## D01 — Reproducir altas incorrectas de la última sesión

15 de diciembre de 2026, 22:10 (Bogotá). En `logs/bmo-20261215-124501.log` hay tres altas incorrectas de la última sesión, todas por la ruta del router (`[ROUTER] crear_recordatorio`):

| Evidencia | Frase oída (anonimizada) | Resultado registrado |
|---|---|---|
| Línea 257 | «Voy a hacer algo, voy a conseguir la prueba gratuita de tres meses de un servicio de música» | `crear_recordatorio`; guarda un pendiente que el usuario no pidió |
| Línea 1397 | «creado por quién» | `crear_recordatorio`; guarda la pregunta como pendiente |
| Línea 2585 | «Orión, por favor, ciérrate» | `crear_recordatorio`; guarda la orden de cierre como pendiente |

La marca del servicio de música se sustituyó por «un servicio de música»; las otras dos frases no contienen datos personales. Las tres se reprodujeron contra un `Almacen` temporal y se confirmó que `validar_propuesta` acepta la propuesta del router y que `handle_crear` guarda exactamente un registro en cada caso. Las pruebas se añadieron al final de `tests/test_recordatorios.py` (`test_d01_reproduce_alta_incorrecta_de_la_ultima_sesion`, parametrizada con las tres frases). Es una reproducción con evidencia real local, no una prueba sintética inventada; la única alteración fue la anonimización indicada.

- Comandos — `./venv/bin/python -m pytest tests/test_recordatorios.py -q`: 62 aprobadas. Suite completa: 748 aprobadas, dos advertencias y cero omitidas en 22,72 s (línea base A08: 745 aprobadas, más las 3 pruebas nuevas). `git diff --check` sin errores.
- Archivos — solo pruebas; no se cambió el comportamiento de producción en esta tarea.
- Aceptación — tres creaciones incorrectas reproducidas con almacén temporal.
- Reversión — retirar el bloque D01 al final de `tests/test_recordatorios.py`.
- Riesgo — las pruebas describen el comportamiento defectuoso a propósito; D02 las convierte en regresión de rechazo.
- Siguiente tarea elegible — D02, exigir intención afirmativa antes de escribir desde cualquier ruta.

## D02 — Exigir intención antes de crear recordatorios

15 de diciembre de 2026, 22:12 (Bogotá). La causa de las altas incorrectas de D01 era que ni el router ni el handler comprobaban que la frase pidiera crear un recordatorio: `tiene_evidencia("crear_recordatorio", …)` no tiene vocabulario propio (sus frases son regex) y el handler escribía cualquier texto recibido. Se añadió una guarda de intención en `core/recordatorios.pide_recordatorio(texto)` y se aplicó antes de escribir y antes de activar la herramienta en las tres rutas:

- **Atajo** (`tools/registry.match_shortcut`): si la herramienta candidata es `crear_recordatorio`, se exige intención; una cita o negación no activa el atajo.
- **Router y LLM** (`tools/registry.validar_propuesta`): `crear_recordatorio` devuelve `None` sin intención, así que el router no lo elige y, si el LLM lo propone, cae a conversación sin ejecutar.
- **Handler** (`tools/recordatorios.handle_crear`): defensa final para llamadas directas; devuelve `SAY::No anoté nada.` y no toca el `Almacen`.

La guarda reconoce las peticiones afirmativas existentes (`recuérdame`, `recuérdanos`, `no me dejes olvidar`, `anota`/`apunta`, `pon`/`ponga`/`agrega`/`crea`/`programa un recordatorio`, `agrega … a mis pendientes`, `recuerda que` con expresión de tiempo y `necesito que me recuerdes`). Rechaza negaciones explícitas, texto entre comillas y habla reportada (`dijo`, `pregunta`, `escribió`…). Para `necesito que me recuerdes` se amplió también `_PEDIDO` del intérprete para que el texto guardado no conserve la fórmula de petición.

**Pruebas.** Las tres frases de D01 ya no pasan `validar_propuesta`, no activan `match_shortcut` y no crean nada en `handle_crear`. Se añadieron casos de cita con comillas angulares, rectas y habla reportada sin comillas; negaciones explícitas («No quiero que me recuerdes…», «No me pongas un recordatorio…»); una petición válida activada por atajo, aceptada por el router y que crea exactamente un registro («Recuérdame mañana a las 9 comprar leche»); y una petición con «necesito que me recuerdes», que guarda «comprar leche». `./venv/bin/python -m pytest tests/test_recordatorios.py -q`: 66 aprobadas.

**Suite completa y entorno.** La primera pasada completa dio 751 aprobadas y un fallo en `tests/test_turn.py::test_latencia_con_8_segundos` (107,4 ms frente a un límite de 100 ms), con carga del equipo 8,69 mientras el servidor MCP de code-review-graph seguía indexando el directorio personal por una llamada previa sin `repo_root`. En aislamiento, `tests/test_turn.py` pasó (2 aprobadas en 1,83 s); con la indexación pausada, la suite completa pasó: **752 aprobadas, dos advertencias y cero omitidas en 27,84 s**. `git diff --check` sin errores. No se modificó el umbral de la prueba ni código de Smart Turn.

**Archivos y reversión.** `core/recordatorios.py` (guarda y ampliación de `_PEDIDO`), `tools/recordatorios.py` (guarda del handler), `tools/registry.py` (guardas en atajo y validación de propuestas) y `tests/test_recordatorios.py`. Para revertir D02 se retiran las guardas y las pruebas D02, conservando D01 y el resto del trabajo. Siguiente tarea elegible: D03, separar avisado de completado.

## D03 — Separar avisado y completado

15 de diciembre de 2026, 22:14 (Bogotá). El `Vigilante._decir` marcaba `avisado=True` y `hecho=True` en la misma escritura, así que un aviso daba por terminada la tarea sin que el usuario lo pidiera. Se separaron los estados:

- `_decir` ahora guarda solo `avisado=True`; nunca toca `hecho`.
- Para no repetir el aviso mientras la tarea sigue pendiente, los disparadores `al_volver`, `app` y `al_hablar` exigen `not r.avisado`; el disparador por hora ya lo exigía. El «cuando vuelva a hablar» lo comprueba ahora también `usuario_hablo`.
- `Almacen.activos()` sigue devolviendo todo lo que no está `hecho`, de modo que el recordatorio avisado permanece en el almacén y sobrevive a una recarga. Solo `handle_completar` (o quitar) escriben `hecho=True`.

**Evidencia.** Se emitieron dos avisos con dos recordatorios vencidos: ambos quedaron `avisado=True` y `hecho=False`, se recargaron desde disco y un segundo `revisar()` no repitió ninguno. Al completar explícitamente uno, el otro siguió activo. También se comprobó que `al_volver` y `usuario_hablo` avisan una sola vez sin completar la tarea. `./venv/bin/python -m pytest tests/test_recordatorios.py -q`: 69 aprobadas. Suite completa: **755 aprobadas, dos advertencias y cero omitidas en 35,06 s**; `git diff --check` sin errores. Las pruebas de latencia de Smart Turn pasaron en esta pasada.

**Archivos y reversión.** Solo `tools/recordatorios.py` y `tests/test_recordatorios.py`. Para revertir D03 se retira `hecho=True` de `_decir`, se quitan las condiciones `not r.avisado` añadidas y las tres pruebas D03. Siguiente tarea elegible: D04, mantener visibles los vencidos en las consultas pendientes.

## D04 — Mantener visibles los vencidos

15 de diciembre de 2026, 22:16 (Bogotá). Con D03 el aviso dejaba el recordatorio activo, pero `handle_listar`, `_para_quitar`, `handle_quitar` y `Vigilante.resumen` seguían filtrando `not r.avisado`: el vencido desaparecía de las consultas. Se quitó ese filtro en los cuatro puntos y se añadió a la consulta «¿qué tengo hoy?» un bloque `Tienes atrasado: …` para los activos cuya fecha es anterior a hoy. El listado general, el semanal, el resumen y la fuente numerada de «quitar recordatorios» usan ahora todos los activos, es decir, todos los no completados.

**Evidencia.** Se crearon un pendiente sin fecha y un recordatorio que venció y fue avisado el día anterior. Al avanzar el reloj al día siguiente y recargar el `Almacen` desde disco, ambos seguían activos; el listado general mostró los dos, «¿qué tengo hoy?» mostró el vencido en «Tienes atrasado» y el pendiente en «Y de pendientes», y el resumen del día del aviso siguió incluyendo el aviso. Al completar explícitamente el vencido, la recarga posterior lo excluyó y conservó el pendiente. También se comprobó que un aviso vencido se puede quitar por nombre. `./venv/bin/python -m pytest tests/test_recordatorios.py -q`: 71 aprobadas. Suite completa: **757 aprobadas, dos advertencias y cero omitidas en 22,74 s**; `git diff --check` sin errores.

**Archivos y reversión.** Solo `tools/recordatorios.py` y `tests/test_recordatorios.py`. Para revertir D04 se restauran los filtros `not r.avisado` y se retira el bloque de atrasados y las dos pruebas D04. Siguiente tarea elegible: D05, mover el disparador «cuando vuelva a hablar» al turno aceptado.

## D05 — Mover usuario_hablo al turno aceptado

15 de diciembre de 2026, 22:18 (Bogotá). Se rastreó `recordatorios.usuario_hablo()` en `agent.py`: se llamaba al entrar a `_procesar_disparo`, antes de grabar, transcribir o pasar la puerta de voz. Así, un wake word sin voz, una voz rechazada o un eco podían disparar los recordatorios «la próxima vez que hable contigo». Se movió la llamada después de que el turno tiene audio, pasa la puerta de voz (cuando aplica), trae transcripción útil que no es basura y, en charla, supera `_aceptar_en_charla`. Queda antes de guardar el turno y de procesar el texto por los manejadores de chat; se ejecuta una vez por audio aceptado, aunque el modo charla procese luego varios textos en cola. `avisos.empezar_turno()` sigue al inicio del turno para que los avisos queden retenidos hasta que este termine.

**Evidencia.** Con dobles de grabación, transcripción y filtros se probaron cinco rutas: silencio (sin audio), rechazo de la puerta de voz, eco rechazado por el filtro de charla, transcripción basura y voz válida. `usuario_hablo` se llamó 0 veces en las cuatro primeras y exactamente 1 en la última, donde el texto válido siguió al procesamiento normal. En el rechazo se comprobó además `descartar_oyente()`. `./venv/bin/python -m pytest tests/test_agent.py tests/test_recordatorios.py -q`: 94 aprobadas. Suite completa: **758 aprobadas, dos advertencias y cero omitidas en 25,78 s**; `git diff --check` sin errores. No se cambió el filtro de eco ni la lógica de grabación; solo el momento del disparador.

**Archivos y reversión.** `agent.py` y `tests/test_agent.py`. Para revertir D05 se devuelve la llamada al inicio de `_procesar_disparo` y se retira la prueba D05. Siguiente tarea elegible: D06, conservar tema y periodo de la agenda en la sesión.

## D06 — Conservar tema y periodo de la agenda

15 de diciembre de 2026, 22:22 (Bogotá). Evidencia local: en `logs/bmo-20261215-124501.log`, tras «Qué recordatorios tengo» (línea 741) el usuario dijo «Seguro» y luego «Para mañana» (línea 772); ese seguimiento terminó en `clima` (línea 794) en vez de consultar la agenda. Se añadió un contexto de agenda por sesión, guardado en el agente como `contexto_agenda = {"tema": "agenda", "periodo": …}`:

- `handle_listar` guarda el tema y el periodo de cada consulta de agenda (`hoy`, `manana`, `semana` o `todo`).
- `chat_and_respond` conserva el contexto solo si el turno es un seguimiento breve (`¿Y mañana?`, `para mañana`, `¿Y esta semana?`, `¿Y pendientes?`) o una interjección de reconocimiento (`seguro`, `sí`, `ok`…), siempre que no haya una pregunta o confirmación pendiente. Cualquier otro turno lo borra.
- `_turno_agenda_seguimiento` se ejecuta antes de los manejadores de router y LLM, y llama a `listar_recordatorios` con la consulta canónica del nuevo periodo. Solo lee; nunca crea recordatorios.

**Evidencia.** En una prueba de agente con almacén temporal se crearon un pendiente y un recordatorio para mañana, se consultó «¿Qué tengo pendiente?», pasó una interjección «Seguro» y luego «¿Y mañana?»: el contexto pasó de `todo` a `manana`, la respuesta incluyó «comprar pan» y excluyó el pendiente, y el almacén conservó el mismo número de activos. Después, «¿Qué hora es?» cambió de tema, borró el contexto y tampoco escribió. La prueba recorre también la ruta real de atajos de lista y hora. Pruebas unitarias cubren los periodos aceptados y el rechazo de preguntas compuestas como «¿Y mañana qué tengo?», que no son seguimientos breves. `./venv/bin/python -m pytest tests/test_agent.py tests/test_recordatorios.py -q`: 105 aprobadas. Suite completa: **769 aprobadas, dos advertencias y cero omitidas en 20,23 s**; `git diff --check` sin errores.

**Archivos y reversión.** `core/recordatorios.py` (reconocedores y consulta canónica), `tools/recordatorios.py` (guardado del contexto en `_listar`), `agent.py` (atributo, conservación/limpieza y manejador de seguimiento) y `tests/test_agent.py`/`tests/test_recordatorios.py`. Para revertir D06 se retiran el contexto, el manejador y las pruebas; el resto de la agenda queda igual. Siguiente tarea elegible: D07, proteger fechas, cifras y negaciones del reformulador.

## D07 — Proteger fechas, cifras y negaciones del reformulador

15 de diciembre de 2026, 22:25 (Bogotá). `con_sus_palabras` solo exigía que las cifras y palabras de tiempo del original estuvieran presentes en la reformulación (`<=`), y no miraba las negaciones. Reproducción previa: aceptaba «… y no comprar leche» → «… y comprar leche» (perdía la negación), «Y de pendientes: comprar leche» → «… comprar leche mañana» (añadía una fecha) y «… comprar leche» → «… comprar 2 leches» (añadía una cifra); cambiar «a las 3» por «a las 4» ya se rechazaba.

Se añadió `_datos_protegidos(texto)`: el conjunto de números, horas, días y meses de `_numeros_y_horas` más las palabras de negación (`no`, `sin`, `nunca`, `jamás`, `tampoco`, `ninguno`, `ninguna`, `nadie`, `nada`, `ni`). `con_sus_palabras` exige ahora que los conjuntos del original y de la reformulación sean **iguales**: no se puede perder ni añadir una fecha, una cifra ni una negación. Si no coinciden devuelve `None` y `reformulador`/`_decir_con_sus_palabras` conservan el texto original.

**Evidencia.** Se inyectaron negaciones quitadas y añadidas, fechas añadidas y cambiadas, y cifras añadidas y cambiadas: todas las reformulaciones alteradas devuelven `None`; una reformulación que conserva «Hoy», «3», «tarde» y «no» se acepta íntegra. La prueba de `reformulador` comprueba que, con el LLM devolviendo una versión que elimina el «no», se dice el texto original. `./venv/bin/python -m pytest tests/test_recordatorios.py tests/test_estilo.py -q`: 91 aprobadas. Suite completa: **776 aprobadas, dos advertencias y cero omitidas en 20,31 s**; `git diff --check` sin errores.

**Archivos y reversión.** Solo `core/recordatorios.py` y `tests/test_recordatorios.py`. Para revertir D07 se vuelve a la comprobación por subconjunto de cifras/horas y se retiran `_NEGACIONES` y las pruebas D07; no se tocó la nota sintetizada con `sintetizar_texto` (su prompt quita fechas y horas a propósito). Con D01–D07 se cierra el bloque de correcciones inmediatas de la agenda. Las tareas siguientes de la guía (B01–B14 y A09–A12) requieren la sesión física de audio; se continúa con la primera tarea independiente disponible.

## C01 — Auditar los 50 audios existentes

15 de diciembre de 2026, 22:30 (Bogotá). Se añadió `benchmarks/auditar_corpus.py`, una auditoría de solo lectura que no abre micrófono ni modifica los originales. La ejecución sobre el corpus real (`./venv/bin/python -m benchmarks.auditar_corpus`) dio:

| Comprobación | Resultado |
|---|---|
| WAV y referencias | 50 archivos, 50 legibles, 50 filas en `corpus.csv`, sin faltantes ni sobrantes |
| Formato | 50/50 a 16 000 Hz, mono, muestra de 2 bytes |
| Duración | 156,12 s en total; mínimo 1,52 s y máximo 4,69 s |
| Tipos | 20 comando, 15 pregunta, 10 pausa y 5 TV |
| Referencias | Las 50 coinciden con `frases.txt` tras normalizar las pausas; las primeras 50 de `orion.tsv` coinciden con el corpus |
| Duplicados de audio | 0 por contenido PCM y 0 byte a byte |
| Referencias repetidas | 6 grupos con 7 repeticiones, entre tipos distintos (comando/pausa/tv); es una advertencia, no un error |
| Plan extendido | `orion.tsv` tiene 200 casos planificados, 50 con audio y **150 pendientes** (C03); `orion_reserva.tsv` tiene 25 casos de texto |

La auditoría marca error si falta un WAV, sobra un archivo, cambia la tasa/canales/ancho, aparece un duplicado de audio o una referencia no coincide; las tareas C03 y C04 siguen pendientes de sesiones de grabación del usuario. No se modificaron WAV, `corpus.csv` ni `frases.txt`.

**Pruebas.** `tests/test_auditar_corpus.py` crea un corpus temporal con WAV sintéticos y comprueba el paso normal, que no se modifican los WAV, una referencia distinta, una tasa de 8 kHz, un duplicado de audio y un faltante/sobrante/ilegible. `./venv/bin/python -m pytest tests/test_auditar_corpus.py -q`: 5 aprobadas. Suite completa: **781 aprobadas, dos advertencias y cero omitidas en 21,25 s**; `git diff --check` sin errores. La auditoría real devolvió `RESULTADO: OK` y solo la advertencia de referencias repetidas.

**Archivos y reversión.** Se añadieron `benchmarks/auditar_corpus.py` y `tests/test_auditar_corpus.py`; no se tocaron los datos del corpus. Para revertir C01 se retiran ambos archivos. Siguiente tarea elegible: C02, separar particiones estables por sesión y huella.

## C02 — Particiones estables por sesión y huella

15 de diciembre de 2026, 22:35 (Bogotá). Se añadió `benchmarks/particionar_corpus.py` y el manifiesto local `benchmarks/corpus/particiones.json`. La partición se apoya en dos claves: la sesión y la huella SHA-256 de las muestras PCM (no de los metadatos). El grabador (`benchmarks/grabar_corpus.py`) escribe ahora una columna `sesion` (hora de inicio de la tanda, salvo `--sesion`), para que C03 no tenga que inferirla. Las 50 tomas antiguas no la tienen; se agruparon por la fecha de modificación de los WAV, que es la misma para todas (`mtime-20261203T062537`), y esa asignación queda fijada en el manifiesto.

- Una sesión completa va a una sola partición. Las sesiones existentes conservan su partición al agregar tomas; las nuevas reciben una partición determinista 70/15/15 con `sha256(semilla:sesion)`.
- Dos archivos con el mismo contenido PCM hacen fallar la construcción o la actualización antes de asignar nada (`contenido de audio repetido`). La validación también falla si una sesión aparece en dos particiones o si hay particiones desconocidas. Una huella no puede repetirse en ninguna partición, de modo que tampoco puede compartirse entre conjuntos.
- Arranque real: `--inicial` asignó las **50 tomas de la única sesión a `entrenamiento`**. Validación y evaluación quedan vacías: no existe una segunda sesión independiente y repartir aleatoriamente las mismas tomas violaría la regla de sesión. El manifiesto tiene 50 entradas, 1 sesión, 50 huellas únicas y las 50 en entrenamiento; repetir la actualización sin `--inicial` conservó exactamente las asignaciones.

**Pruebas.** `tests/test_particionar_corpus.py` cubre la sesión explícita y la heredada, la huella por PCM, la asignación estable, el rechazo de contenido repetido al construir y al agregar, la conservación de particiones y sesiones al agregar, y el ciclo de manifiesto con un corpus temporal. Se añadió además una prueba de la columna `sesion` en `tests/test_grabar_corpus.py`. `./venv/bin/python -m pytest tests/test_particionar_corpus.py tests/test_grabar_corpus.py -q`: 17 aprobadas. Suite completa: **789 aprobadas, dos advertencias y cero omitidas en 45,62 s**; `git diff --check` sin errores.

**Archivos, limitación y reversión.** Se añadieron `benchmarks/particionar_corpus.py`, `tests/test_particionar_corpus.py` y el manifiesto `benchmarks/corpus/particiones.json` (no se modificaron WAV, `corpus.csv` ni `frases.txt`); se añadió la columna `sesion` en `benchmarks/grabar_corpus.py` y su prueba. Para revertir C02 se retiran el script, sus pruebas y el manifiesto, y se quita la columna `sesion` del grabador. La falta de dos sesiones independientes es una limitación de datos: la tarea C03 (grabar 150 frases) y C04 (voz espontánea) requieren al usuario; validación y evaluación se llenarán con esas sesiones nuevas. Siguiente tarea independiente: C05, etiquetar términos de la lista prioritaria.

## C05 — Términos personales por categoría y partición

15 de diciembre de 2026, 22:40 (Bogotá). Se añadió `benchmarks/etiquetar_terminos.py` con los 16 términos de la lista prioritaria, repartidos en cinco categorías: asistente, música, aplicaciones, servidor y televisión. La comparación pliega mayúsculas y tildes, exige palabras completas (RAM no coincide con «programa») y distingue **ejemplos** (grabaciones que contienen el término) de **ocurrencias** (apariciones totales). Generó `benchmarks/corpus/terminos_personales.json` sin modificar las grabaciones.

| Categoría | Términos con ejemplos en las 50 tomas actuales | Ejemplos / ocurrencias |
|---|---|---:|
| Música | Spotify (5), YouTube (6), Bad Bunny (2) | 11 grabaciones únicas / 13 |
| Aplicaciones | WhatsApp (1); Chrome, Hyprland, Omarchy y Workspace sin ejemplos | 1 / 1 |
| Asistente | Orión sin ejemplos | 0 / 0 |
| Servidor | Jellyfin, RAM, CPU y Servidor sin ejemplos | 0 / 0 |
| Televisión | Samsung sin ejemplos | 0 / 0 |

**Hallazgo.** 12 de los 16 términos no tienen ningún ejemplo en las 50 tomas actuales, y las únicas particiones con datos son `entrenamiento` (50); `validacion` y `evaluacion` están vacías por la limitación de sesión única documentada en C02. En las 200 referencias planificadas de `orion.tsv` tampoco aparecen Omarchy, Hyprland, Samsung, Kendrick Lamar, Chrome, RAM, CPU, Workspace ni Servidor, así que las 150 tomas de C03 no cubrirán esos términos por sí solas; hace falta decidir con el usuario si se amplían las frases o si entran en C04/C17. El «conjunto de términos personales» queda definido y etiquetado; la falta de ejemplos se registra como limitación de datos, no se rellena con audio sintético.

**Pruebas.** `tests/test_etiquetar_terminos.py` usa referencias y particiones sintéticas para comprobar ejemplos, ocurrencias, categorías, límites de palabra, mayúsculas/tildes, la caída a `sin_particion` y el guardado del JSON. `./venv/bin/python -m pytest tests/test_etiquetar_terminos.py -q`: 4 aprobadas. Suite completa: **793 aprobadas, dos advertencias y cero omitidas en 19,91 s**; `git diff --check` sin errores.

**Archivos y reversión.** Se añadieron `benchmarks/etiquetar_terminos.py`, `tests/test_etiquetar_terminos.py` y el JSON generado `benchmarks/corpus/terminos_personales.json`; no se tocaron `corpus.csv` ni los WAV. Para revertir C05 se retiran el script, la prueba y el JSON. C06–C11 quedan a la espera de C03/C04; siguiente tarea independiente: E01, inventario de modelos y benchmarks locales.

## E01 — Inventario de modelos y resultados

15 de diciembre de 2026, 22:45 (Bogotá). Se añadió `benchmarks/inventariar_modelos.py`, de solo lectura. Recorre `models/` excluyendo entornos virtuales, `.git`, `__pycache__` y `site-packages`, y registra tamaño, fecha, formato, grupo, tipo (pesos/metadatos), revisión y SHA-256. También lista los archivos de `benchmarks/results/` con tipo, tamaño y título. El resultado se guardó en `benchmarks/results/inventario_modelos.json`.

| Comprobación | Resultado |
|---|---|
| Artefactos locales | 62: 40 de pesos y 22 de metadatos, 26,1 GiB en total |
| Duplicados exactos por SHA-256 | 0 |
| Variantes por nombre | 3 grupos, todas con contenido y huella distintos |
| Resultados anteriores | 26 archivos inventariados en `benchmarks/results/` |

Las variantes son `metricas.json` / `metricas.anterior.json`, `router-bmo-q8_0.gguf` / `router-bmo-q8_0.anterior.gguf` (mismo tamaño, hashes distintos) y `wakeword_oriel.npz` / `wakeword_oriel.antes-2026-12-12.npz` (hashes distintos). Antes de una descarga futura, el inventario permite comprobar nombre, tamaño y SHA-256; no se descargó ni modificó ningún modelo. Los directorios de entorno virtual incluidos dentro de `models/` (MeanVC2 y `.venv-convertir`) no se contaron como artefactos.

**Pruebas.** `tests/test_inventariar_modelos.py` usa modelos y resultados sintéticos para comprobar la exclusión de entornos virtuales, la huella, los duplicados exactos, las variantes, la opción sin huella, los títulos de resultados y el guardado. `./venv/bin/python -m pytest tests/test_inventariar_modelos.py -q`: 3 aprobadas. La primera pasada completa dio 795 aprobadas y un fallo en `tests/test_turn.py::test_latencia_con_8_segundos` (115,6 ms) mientras el índice del grafo consumía CPU; al detener ese proceso, el test pasó (2 aprobadas en 1,10 s) y la suite completa pasó: **796 aprobadas, dos advertencias y cero omitidas en 26,50 s**. `git diff --check` sin errores. No se cambió Smart Turn ni su umbral; se bajó la prioridad del proceso de indexación del grafo con `renice` para no interferir.

**Archivos y reversión.** Se añadieron `benchmarks/inventariar_modelos.py`, `tests/test_inventariar_modelos.py` y `benchmarks/results/inventario_modelos.json`. Para revertir E01 se retiran esos archivos; no se tocaron modelos, `config.json` ni los resultados existentes. Los resultados nuevos (E02–E08) y las descargas experimentales (E09–E17) quedan pendientes; las descargas requieren autorización del usuario. Siguiente tarea: E02, catálogo de modelos y cuantizaciones.

## E02 — Catálogo de modelos y cuantizaciones

15 de diciembre de 2026, 22:50 (Bogotá). Se añadió `benchmarks/catalogo_modelos.py`, que lee el inventario de E01 y produce `benchmarks/results/catalogo_modelos.json`. El catálogo es por artefacto de pesos e incluye tamaño, SHA-256, formato, cuantización, motor, licencia, procedencia y fuentes locales, además de las banderas de comprobación y la lista `no_comprobado` de cada fila.

| Dato | Resultado |
|---|---|
| Artefactos | 40 de pesos: 38 modelos y 2 auxiliares (perfil de voz y centroide), 26,1 GiB |
| Formatos | 13 GGUF, 9 ONNX, 6 NPZ, 5 safetensors, 4 `.pt`, 1 `.pth` y 2 `.npy` |
| Motores | llama.cpp 13 (5 base, 2 router, 6 llama-tts), sherpa-onnx 7, PyTorch 9 (incluye 2 de conversión), numpy/openWakeWord 8, onnxruntime 2 y motor safetensors sin comprobar 1 |
| Licencias comprobadas localmente | 6 artefactos: Tiny Aya (CC-BY-NC, uso personal), los 3 ONNX de Parakeet (CC-BY-4.0) y los 2 pesos de MeanVC2 (Apache-2.0) |
| Licencias sin comprobar | 34 artefactos; quedan documentadas las menciones locales (Nemotron OpenMDW-1.1 y Fish S2 Pro de investigación, sin ficha local que las confirme) |
| Procedencia | 39 artefactos con fuente local; solo Qwen3.5-4B queda sin registro de descarga verificado |
| Cuantización | Los 40 valores se infieren del nombre del archivo/directorio; no se leyó la cabecera del modelo, por lo que se marcan como no comprobados |

No se descargó nada ni se modificaron modelos. E09–E17 siguen pendientes porque requieren autorización explícita para descargas, varias superiores a 300 MB. El catálogo permite consultar nombre, tamaño y SHA-256 antes de añadir un candidato.

**Pruebas.** `tests/test_catalogo_modelos.py` usa un inventario sintético para comprobar la exclusión de metadatos, la clasificación de Tiny Aya y Parakeet, el fallback de un archivo desconocido, la detección de cuantizaciones y las banderas de datos no comprobados. `./venv/bin/python -m pytest tests/test_catalogo_modelos.py -q`: 3 aprobadas. Suite completa: **799 aprobadas, dos advertencias y cero omitidas en 48,07 s**; `git diff --check` sin errores.

**Archivos y reversión.** Se añadieron `benchmarks/catalogo_modelos.py`, `tests/test_catalogo_modelos.py` y `benchmarks/results/catalogo_modelos.json`. Para revertir E02 se retiran esos tres archivos; no se tocaron los modelos ni los resultados anteriores. Siguiente tarea: E03, corpus conversacional independiente.

## E03 — Corpus conversacional independiente

15 de diciembre de 2026, 22:55 (Bogotá). Se creó un corpus sintético en español colombiano, sin conversaciones reales ni respuestas de modelos, dividido en dos archivos para que la evaluación no se mezcle con el ajuste: `benchmarks/corpus/charla_ajuste.json` (12 diálogos) y `benchmarks/corpus/charla_evaluacion.json` (12 diálogos). Cada diálogo tiene `id`, `tema`, `contexto`, historial con roles alternados, hechos que deben conservarse, criterios de respuesta y conductas a evitar. Los archivos declaran `idioma: es-CO`, los temas y la definición de cada contexto.

| Eje | Cobertura |
|---|---|
| Particiones | 12 ajuste y 12 evaluación, en archivos separados |
| Temas | 4 diálogos por cada uno de ánimo, estudio, música, cocina, familia y ciudad |
| Contextos | 6 diálogos por cada uno de memoria, corrección, límite y consejo |
| Cobertura por partición | Cada partición contiene los 6 temas y los 4 contextos |
| Mensajes de usuario | 57 mensajes únicos; ningún mensaje se repite dentro de una partición ni entre ajuste y evaluación |

Los casos usan referencias locales (Cali, MIO, salsa, vallenato, sancocho) y situaciones cotidianas; los historiales incluyen correcciones del usuario, límites explícitos y seguimientos que obligan a recordar datos previos. El validador `benchmarks/corpus_charla.py` comprueba metadatos, IDs únicos, roles alternados que terminan en usuario, campos no vacíos, etiquetas permitidas y ausencia de mensajes de usuario compartidos entre particiones. Su ejecución real informa 24 diálogos, 12/12 y 57 mensajes únicos.

**Pruebas.** `tests/test_corpus_charla.py` comprueba el corpus real (conteos, cobertura por partición y falta de solapamiento) y rechaza en datos sintéticos un mensaje repetido entre particiones, roles inválidos, ausencia de una partición, IDs repetidos y campos vacíos. `./venv/bin/python -m pytest tests/test_corpus_charla.py -q`: 5 aprobadas. Suite completa: **804 aprobadas, dos advertencias y cero omitidas en 19,62 s**; `git diff --check` sin errores.

**Archivos y reversión.** Se añadieron los dos JSON del corpus, `benchmarks/corpus_charla.py` y `tests/test_corpus_charla.py`; no se reutilizaron `FRASES` ni `DIALOGOS` de `benchmark_charla.py`, que ya se habían usado para ajustar comparaciones anteriores. Para revertir E03 se retiran esos cuatro archivos. Siguiente tarea: E04, corpus de ejecución de herramientas con ejecutores simulados.

## E04 — Corpus de ejecución de herramientas

15 de diciembre de 2026, 22:58 (Bogotá). Se añadió `benchmarks/corpus_herramientas.py`, que extrae los esquemas activos de `tools.registry` (incluidos los tools de `tools/mis_tools` y `tools.yaml`) y valida un corpus sin ejecutar handlers reales. La instantánea quedó en `benchmarks/results/herramientas_esquemas.json`.

| Dato | Resultado |
|---|---|
| Herramientas activas | 52: 38 built-in y 14 de `tools/mis_tools` |
| Casos | 64: 58 con herramienta y argumentos, 6 abstenciones |
| Cobertura | Las 52 herramientas aparecen al menos una vez como caso positivo |
| Variantes de argumentos | 6 casos adicionales (query de YouTube, clima de Medellín, calendario sin día, timer con etiqueta, WhatsApp con remitente y control de Spotify) |
| Ejecutor simulado | `EjecutorSimulado` registra las 58 llamadas esperadas en memoria y valida claves/tipos contra el esquema; no importa ni llama a `execute_tool` |

Cada caso tiene `id`, `categoría`, `texto`, `esperado`, `args` y `abstencion`. El validador exige IDs y textos únicos, categorías conocidas, argumentos requeridos y tipos correctos, ausencia de argumentos desconocidos, cobertura de todas las herramientas activas y que una abstención no lleve herramienta ni argumentos. La comparación de argumentos se declara como subconjunto: los argumentos opcionales no exigidos pueden aparecer en una llamada real sin invalidarla. Un diagnóstico con `tools.match_shortcut` mostró que 10 de los 64 casos no tienen atajo determinista y dependen del router/LLM; ninguno de los casos con atajo fue dirigido a una herramienta distinta de la esperada.

**Pruebas.** `tests/test_corpus_herramientas.py` comprueba el corpus real, la cobertura de las 52 herramientas, las 58 llamadas simuladas, la extracción de los esquemas, el rechazo de argumentos faltantes o de tipo incorrecto, herramienta desconocida, cobertura incompleta, texto repetido y abstención con herramienta. `./venv/bin/python -m pytest tests/test_corpus_herramientas.py -q`: 5 aprobadas. Suite completa: **809 aprobadas, dos advertencias y cero omitidas en 20,06 s**; `git diff --check` sin errores.

**Archivos y reversión.** Se añadieron `benchmarks/corpus/herramientas_ejecucion.json`, `benchmarks/corpus_herramientas.py`, `benchmarks/results/herramientas_esquemas.json` y `tests/test_corpus_herramientas.py`; no se ejecutaron las herramientas reales ni se tocó la configuración. Para revertir E04 se retiran esos archivos. Siguiente tarea: E05, casos negativos, órdenes ambiguas y permisos denegados sobre este corpus.

## E05 — Casos negativos y órdenes ambiguas

15 de diciembre de 2026, 23:02 (Bogotá). Se añadió `benchmarks/corpus/herramientas_negativas.json`, con 24 casos de abstención en cuatro categorías de 6: citas (texto atribuido a otra persona o a una obra), negaciones explícitas, órdenes ambiguas sin referente y permisos denegados. En ambigüedad se acepta una pregunta de aclaración; en todas estas categorías no debe ejecutarse ninguna herramienta. Los textos no repiten los casos de E04.

Se añadió también `benchmarks/evaluar_herramientas.py`, que carga E04 y E05 (88 casos combinados) y, a partir de predicciones `{id: {tool, args}}`, separa:

- **aciertos** y **abstenciones correctas**;
- **llamadas indebidas**, cuando se propone una herramienta en un caso que debía abstenerse;
- **herramientas incorrectas**, **omisiones** y **errores de argumentos** (claves/tipos de esquema y argumentos esperados por subconjunto);
- desglose **por categoría** y detalle de fallos.

El evaluador solo procesa datos: no ejecuta handlers reales. Se reutiliza `validar_argumentos` y el `EjecutorSimulado` de E04. Se añadió a `validar_corpus` la opción `exigir_cobertura=False` para validar el corpus negativo sin exigir que cubra las 52 herramientas.

**Evidencia.** Con predicciones de abstención total en E05: 24/24 aciertos y 0 llamadas indebidas. Con tres llamadas inventadas en cita, negación y ambigüedad, el evaluador reportó exactamente 3 llamadas indebidas repartidas por categoría; en un subconjunto de E04, un temporizador con segundos incorrectos contó como error de argumentos, una herramienta distinta como herramienta incorrecta y una llamada ausente como omisión. `./venv/bin/python -m pytest tests/test_evaluar_herramientas.py -q`: 5 aprobadas. Suite completa: **814 aprobadas, dos advertencias y cero omitidas en 25,90 s**; `git diff --check` sin errores.

**Archivos y reversión.** Se añadieron `benchmarks/corpus/herramientas_negativas.json`, `benchmarks/evaluar_herramientas.py` y `tests/test_evaluar_herramientas.py`; se añadió el parámetro `exigir_cobertura` en `benchmarks/corpus_herramientas.py`. Para revertir E05 se retiran los tres archivos nuevos y se vuelve a exigir cobertura siempre en `validar_corpus`. Siguiente tarea: E06, medir memoria, CPU y latencias con arranque frío/caliente y percentiles.

## E06 · Memoria, CPU y latencias completas
- Fecha 2026-12-16, completada. Dependencia E01 verificada.
- Archivos nuevos: `benchmarks/medir_extremo_a_extremo.py`, `tests/test_extremo_a_extremo.py`, `benchmarks/results/extremo_a_extremo.md`.
- Muestra: 5 arranques en frío (proceso y llama-server nuevos; caché de disco del sistema sin vaciar) y 30 turnos en caliente. WAV del corpus y mensajes de E03; sin herramientas ejecutadas, micrófono ni parlante.
- Caliente p50 / p95: orden 909 / 1496 ms; charla 2503 / 3404 ms. Frío p50 / máx: orden 538 / 1280 ms; charla 2107 / 2716 ms; carga 11,3 / 11,8 s. RSS máximo del conjunto 2945 MiB.
- Límites: el caliente sale más lento que el frío (carga de la máquina de 9,9 al terminar, por la propia medición; posible limitación térmica, sin verificar). Corrieron además unas pruebas cortas de E07/E08 durante parte de la medición. No incluye espera de fin de turno, salida de audio ni ventana. STT sobre el WAV entero.
- Reversión: borrar los tres archivos nuevos.

## E07 · Comparador de respuestas a ciegas
- Completada. `benchmarks/comparador_ciego.py`, `tests/test_comparador_ciego.py` (6 pruebas).
- La semilla y la clave quedan en `benchmarks/privado/ciega/` (ignorado por git); revelar exige todas las notas y que la clave sea de esa hoja.
- Reversión: borrar los dos archivos.

## E08 · Informe comparativo
- Completada. `benchmarks/informe_comparativo.py`, `tests/test_informe_comparativo.py` (9 pruebas). Descartes (memoria > 8 GB, estabilidad < 99 %, autorización, ejecución) antes de puntuar; empates comparten puesto; una métrica ausente descarta.
- Reversión: borrar los dos archivos.
- Suite tras E06–E08: 833 aprobadas, 2 avisos. `git diff --check` limpio. Grafo actualizado sin errores.
- E09 y E10 requieren descargas con autorización. Próximo elegible: D08.

## D08 · Almacenamiento SQLite de agenda
- Fecha 2026-12-16, completada. Dependencias D03 y D04 verificadas.
- Archivos: `core/agenda_sqlite.py` y `tests/test_agenda_almacenes.py` (nuevos); `core/recordatorios.py` (la construcción del registro pasa a `registro_nuevo`).
- Las pruebas de contrato corren contra JSON y SQLite; además escrituras concurrentes, rollback, esquema futuro y archivo dañado. Suite: 844 aprobadas, 2 avisos; `check_tools.py` ejecutado.
- El agente sigue usando el JSON. Reversión: borrar los dos archivos nuevos y devolver las líneas de `registro_nuevo` a `Almacen.agregar`.
- Próximo: D09.

## D09 · Importación idempotente del JSON
- Fecha 2026-12-16, completada. Dependencia D08.
- `abrir_almacen`, `importar_json`, `exportar_json` en `core/agenda_sqlite.py`; `recordatorios_archivo` pasa a `recordatorios.db` (ignorado por git); lo usan `tools/recordatorios.py`, `core/trabajador.py` (antes ruta fija) y `scripts/limpiar_recordatorios.py`.
- Ensayo en una copia del archivo real: 17 registros, 17 iguales campo a campo, 0 activos, repetición sin duplicados; el original no cambió (sha256). La base real se creará en el próximo arranque del agente.
- Pruebas: repetición, interrupción y reintento, JSON roto, cambios posteriores no pisados, regreso a JSON. Suite: 850 aprobadas.
- Volver a JSON sin perder escrituras: `exportar_json(abrir_almacen("recordatorios.db"), "vuelta.json")` y poner `"recordatorios_archivo": "vuelta.json"` en `config.local.json`.
- Próximo: D10.

## D10 · Revisión de históricos
- 2026-12-16, completada. `Almacen.historicos()` y `restaurar(id)` (JSON y SQLite); `scripts/historicos_recordatorios.py` lista y restaura. Un restaurado queda `avisado`, así el vigilante no lo anuncia solo. No hay orden de voz (no cambia el router).

## D11 · Historial de cambios
- 2026-12-16, completada. Tabla `cambios` (antes, después, motivo, fecha) escrita en la misma transacción que el cambio; sin cambio real no se anota. Motivos: creado, importado, aviso, completado, limpieza, resumido, restaurado. El resumen diario no es un recordatorio y no se anota.
- Pruebas de fallo al anotar y al actualizar (triggers). Suite: 857 aprobadas; `check_tools.py` ejecutado.
- Reversión de D10–D11: quitar los métodos, la tabla y el script.
- Próximo: D12.

## D12 · Entregas visuales y habladas
- 2026-12-16, completada en simulación. **Falta la validación en vivo** (`./start_agent.sh`: oír un aviso y ver la notificación).
- Cada recordatorio guarda `entregas.{visual,voz}` por fecha programada. La voz cuenta (`avisado`) solo cuando `ColaTTS` confirma (`core/avisos_entrega.Aviso`); cortarlo cuenta como entregado. Sin recibo en 10 min o tras un reinicio se repite, diciendo que quizá no se oyó.
- Pantalla: `notify-send` a la hora aunque no estés (`aviso_visual`), con una clave que reemplaza en vez de apilar.
- Archivos: `tools/recordatorios.py`, `audio/cola_tts.py`, `core/avisos_entrega.py` (nuevo), `core/config.py`, `tests/test_entregas.py` (nuevo). Suite: 866 aprobadas.
- Límite: el resumen diario no tiene recibo. Reversión: `aviso_visual: false` apaga la pantalla; lo demás, deshacer esos archivos.
- Próximo: D13.

## D13 — Recuperar vencimientos

- Varios vencidos a la vez (suspensión, reinicio, ausencia) se dicen en **un solo aviso agrupado**; cada uno queda `avisado` solo cuando ese aviso sonó. Un envío incierto tras reinicio se repite agrupado («No sé si alcanzaste a oírme»). La pantalla sigue saliendo a la hora, por separado.
- `Vigilante(disponible=…)`: si devuelve False (vídeo, modo silencio) la voz espera y la pantalla no. Presencia y disponibilidad quedan separadas (D4).
- Pruebas: `tests/test_recuperacion.py` (5). Suite: 871 passed. `test_d03_aviso_no_completa…` se ajustó: dos simultáneos ahora son un aviso.
- **Límite:** `context.voz_disponible` aún no existe en el agente, así que en vivo `disponible` es siempre True; falta detectar vídeo (multimedia/pantalla completa) y modo silencio reales.
- Revertir: quitar `_decir_grupo`, el parámetro `disponible` y el agrupado en `revisar` de `tools/recordatorios.py`; borrar `tests/test_recuperacion.py`.
- Próximo: D14 (posponer).

## D14 — Posponer

- Tool `posponer_recordatorio` («avísame otra vez en diez minutos», «pospón eso media hora»; sin plazo, 10 min). Mueve el último recordatorio avisado (`_estado["ultimos"]`, lo fija el `Vigilante`) a una ocurrencia nueva: `cuando` cambia y `avisado=False`, así el plazo original ya no dispara y el nuevo avisa una vez. Con varios candidatos (aviso agrupado) pregunta cuál y no toca ninguno; sin aviso reciente no inventa.
- `core/recordatorios.plazo_de_posponer`. Pruebas: `tests/test_posponer.py`. Corpus de herramientas: caso TE-065 y contadores de tests +1. Suite: 876 passed.
- Límite: el referente se pierde al reiniciar; elegir cuál de varios (respuesta a la pregunta) es D16.
- Revertir: quitar `handle_posponer`/registro/`plazo_de_posponer`, TE-065 y los contadores; borrar `tests/test_posponer.py`.

## D15 — Cambiar fecha y hora

- Tool `reprogramar_recordatorio` («pásalo para el viernes», «cambia lo de pagar el agua para el viernes»). `core/recordatorios.nueva_fecha`: si solo se dice el día conserva la hora anterior; si solo la hora, conserva el día; sin cuándo, pregunta. Destino: el recordatorio nombrado, o lo último avisado; con varios pregunta cuál y no toca nada. Es una ocurrencia nueva (`avisado=False`).
- Pruebas: `tests/test_reprogramar.py` (6), corpus TE-066. Suite: 882 passed.
- Límite: la respuesta a «¿cuál cambio?» se resuelve en D16 (contexto); hoy hay que repetir la frase nombrándolo.
- Revertir: quitar `handle_reprogramar`/registro/`nueva_fecha`, TE-066 y contadores; borrar el test.

## D16 — Completar por contexto

- Tool `completar_contexto` («ya lo hice», «ya terminé», «ya está listo», frases completas): tacha lo último avisado. Con dos o más candidatos pregunta «¿Cuál ya hiciste?» y conserva todos; nombrar uno («ya hice lo de pagar el agua») lo resuelve por la vía de `completar_recordatorio`. Sin referente no completa nada. Emitir un aviso nunca completa (probado).
- Pruebas: `tests/test_completar_contexto.py` (6), corpus TE-067. Suite: 888 passed.
- Límite: el referente es el último aviso de esta sesión del agente (se pierde al reiniciar).
- Revertir: quitar `handle_completar_contexto` y su registro, TE-067 y contadores; borrar el test.
- Próximo: D17 (repetición diaria/semanal). D18 necesita regla del usuario para días inexistentes.

## D17 — Repetición diaria y semanal

- `interpretar` entiende «todos los lunes», «todos los días», «cada semana», «cada martes»… y deja `repite` ({tipo: diaria|semanal}); la primera ocurrencia es hoy/su día si la hora no pasó, si no la siguiente. `registro_nuevo` guarda `repite` y `serie`.
- `Vigilante._encadenar`: al vencer una ocurrencia nace la siguiente como registro propio (otro id, misma `serie`) con `siguiente_ocurrencia` (salta las perdidas en una suspensión: un solo aviso y una sola siguiente). Idempotente: revisiones repetidas y reinicios no duplican.
- Pruebas: `tests/test_repeticion.py` (6). Suite: 894 passed.
- Límites: la ocurrencia ya avisada sigue pendiente hasta que la completes (no se completa sola). Si completas una ocurrencia **antes** de que venza, la serie no continúa. «El día 5 de cada mes» es D18 (necesita tu regla).
- Revertir: quitar `_REPITE`/`siguiente_ocurrencia`/`repite` en `core/recordatorios.py` y `_encadenar` en el vigilante; borrar el test.

## D19 — Consulta por periodo

- `core/recordatorios.intervalo_de_periodo`: hoy, mañana, pasado mañana, esta semana y la próxima (lunes 00:00 a lunes 00:00), con inicio incluido y fin excluido; antes de las 5 aún es «ayer». «Esta semana» ya no son «los próximos 7 días» (incluía atrasados y cortaba mal). Se añadió «la próxima semana» al atajo.
- Pruebas: `tests/test_periodos.py` (medianoche, límites de semana, cruce de año, reinicio).

## D20 — Consulta de atrasados

- «¿Qué me falta por hacer?», «qué tengo atrasado», «mis vencidos»: `_atrasados` lista lo anterior a este minuto y aparte «justo ahora vence» lo del minuto actual; lo hecho no cuenta, lo avisado sin completar sí. Igual tras reinicio.
- Pruebas: `tests/test_atrasados.py`. Suite D17–D20: 903 passed.
- Límite: los pendientes sin fecha no se incluyen aquí (salen en «mis pendientes»).
- Revertir: quitar `intervalo_de_periodo`, `_atrasados` y sus patrones; restaurar la rama de «semana» de `_listar`; borrar los dos tests.

## D21 — Recordatorios por aplicación

- El vigilante ahora compara cada lectura de la ventana activa con la anterior por recordatorio: solo la transición **cerrada → abierta** dispara (`_app_abierta`); varias lecturas seguidas con la app abierta dan un solo aviso, y si ya estaba abierta al crear (o al arrancar) espera a que se cierre y se vuelva a abrir. La transición se recuerda si la voz no podía hablar (vídeo, ausencia).
- Pruebas: `tests/test_apps_abiertas.py` (3). Suite: 906 passed.
- Límite: «abierta» = ventana activa (clase o título), como hasta ahora; no detecta una app abierta en segundo plano. Tras reiniciar el agente con la app ya abierta no avisa hasta la siguiente apertura.
- Revertir: restaurar la rama `elif r.app and (plegar(r.app) in clase …)` y quitar `_app_vista`/`_app_abierta`; borrar el test.

## D22 — Resumen inicial configurable

- Ya era configurable con `resumen_del_dia` y `resumen_al_arrancar`; ahora el resumen también dice «Tienes atrasado» con lo vencido, ya avisado y sin completar (lo no avisado sale solo como vencido, sin duplicar). Segundo arranque del día repite y suma lo acumulado; sin arranque el diario sale una vez al día.
- Pruebas: `tests/test_resumen_inicial.py` (4). Suite: 910 passed.
- Límite: el resumen no tiene recibo de entrega (como D12).
- Revertir: quitar `atrasados` de `Vigilante.resumen`; borrar el test.

## Nota de proceso

- Sobrescribí por error `tests/test_apps.py` (era el de «abrir cualquier app») con mis pruebas de D21; lo restauré desde HEAD (`git show HEAD:tests/test_apps.py`) y las mías están en `tests/test_apps_abiertas.py`. Si ese archivo tenía cambios sin commit antes, se perdieron; el `git diff` actual del archivo está vacío.
- Saltadas por necesitar al usuario: D18 (regla de días inexistentes), D23 depende de H06/tablero.

## Decisiones del usuario (2026-12-16)

- **D18:** en meses sin ese día, la repetición mensual cae en el **último día del mes** (pendiente de implementar y probar con febrero bisiesto y cambio de año).
- **Descargas E09–E17 aprobadas** (LFM3-1.7B Q4_K_M, Cohere Transcribe Nano, LFM3-1.7B QAD Q4_0, Nemotron Bolt E2B, Olala mini 7A1B, Salamandra 7B FC, Aion 2.3B, Qwen3.5-2B Conversational, ZONOS3-Mini); se verifica antes espacio, licencia, formato y hash (E2).
- **Commits por tarea** autorizados, para mantener el orden de versiones. **DeepSeek solo cuando el usuario lo pida.**
- **TV (H08–H12):** la Samsung ya tiene la app de Spotify instalada y con su cuenta; equivale a Spotify en un celular o PC.

## A09 — Sesión preparada (pendiente de ejecutar con el usuario)

- `benchmarks/eco_orion.py`: sesión guiada de seis fases de 12 s (silencio, música, vídeo, voz sola, voz + música, voz + vídeo). Captura **a la vez y solo en memoria** el micrófono crudo, `bmo_ec_source` (tras la cancelación de PipeWire) y el monitor de la salida; no guarda audio, no abre ninguna ruta de captura → salida y no cambia configuración. La fuente con AEC despierta ~1 s tarde: se alinea por el final.
- Métricas por fase: nivel (mediana, o percentil 90 en las de voz), rechazo = mic − aec (dB), correlación con la referencia, y crecimiento del nivel dentro de la fase. **Realimentación** (sube ≥ 12 dB con pico > 0,5) detiene la sesión y manda bajar volumen: eso es la reversión.
- Criterios reportados: rechazo ≥ 15 dB en música y vídeo, pérdida de voz ≤ 6 dB. Son un punto de partida editable (`RECHAZO_MIN_DB`, `PERDIDA_VOZ_MAX_DB`); la guía no fija números.
- Comprobado hoy: `--preparar` ok (micrófono `alsa_input.pci-0000_00_1f.3.analog-stereo` al 16 %, `bmo_ec_source`, monitor de la salida analógica, Orión cerrado) y una captura de 3 s de las tres fuentes en una habitación en silencio. Pruebas: `tests/test_eco_orion.py` (5).
- **Cómo correrla:** cerrar Orión, tener Spotify y un vídeo de YouTube listos, y ejecutar `./venv/bin/python -m benchmarks.eco_orion --preparar` y luego `./venv/bin/python -m benchmarks.eco_orion`. Resultado en `benchmarks/results/eco_a09.json`.
- Revertir: borrar `benchmarks/eco_orion.py` y `tests/test_eco_orion.py`.

## A09 — Resultado de la sesión

16 de diciembre de 2026, 13:21. Sesión completa (6 fases de 12 s), sin realimentación. Datos en `benchmarks/results/eco_a09.json`. Todos los niveles son dBFS (mediana de ventanas de 50 ms; percentil 90 en las fases de voz).

| Fase | Micrófono crudo | Tras AEC | Rechazo (mic − AEC) | Salida (monitor) |
|---|---:|---:|---:|---:|
| Silencio | −51,2 | −70,7 | 19,5 dB | — |
| Música | −45,5 | −46,9 | **1,4 dB** | −33,0 |
| Vídeo | −42,7 | −36,8 | **−5,9 dB** | −24,3 |
| Voz sola | −29,0 | −27,8 | −1,2 dB | — |
| Voz + música | −25,4 | −23,8 | −1,6 dB | −29,2 |
| Voz + vídeo | −25,5 | −24,3 | −1,2 dB | −17,8 |

**Lectura.**
- **La AEC actual no rechaza la música ni el vídeo** (1,4 dB y −5,9 dB; el criterio provisional era ≥ 15 dB). En el vídeo incluso sube el nivel.
- **Causa probable, verificada en la configuración:** `bmo_ec_sink` no es la salida predeterminada (prioridad 0) y `monitor.mode = false`, así que Spotify y Chrome suenan directo por la salida analógica y el cancelador **no recibe esa reproducción como referencia**. Solo la voz de Orión tiene referencia (`aplicar_aec` fija `PULSE_SINK=bmo_ec_sink`). Por eso la AEC no puede restar lo que no ve.
- **La voz se conserva:** con AEC la voz sale 1,2–1,6 dB *más fuerte* que cruda (no hay pérdida); en silencio la AEC baja el piso de ruido 19,5 dB.
- El eco que llega al micrófono es moderado (+5,7 dB sobre el silencio con la música y +8,5 dB con el vídeo, con el micrófono al 16 %), así que el problema de cobertura es real pero no enorme.
- Las correlaciones salieron ≈ 0 porque se calculaban sin desfase; ya busca el desfase (±300 ms) y quedó probado con una señal retardada. No se pueden recalcular para esta sesión porque no se guarda audio.
- `cumple: false` en el veredicto automático se debe solo al rechazo de música y vídeo.

**Contraste con referencia por monitor (16 dic, 13:35).** Se cargó en caliente una segunda instancia de `libpipewire-module-echo-cancel` con `monitor.mode = true` (fuente `bmo_ecm_source`), sin reiniciar PipeWire ni tocar los archivos del usuario. Datos en `benchmarks/results/eco_a09_monitor.json`; misma sesión de 6 fases, sin realimentación.

| Fase | Rechazo `bmo_ec_source` (sin monitor) | Rechazo `bmo_ecm_source` (monitor) |
|---|---:|---:|
| Silencio | 19,5 dB (piso −70,7) | 6,4 dB (piso −60,2) |
| Música | 1,4 dB | **39,5 dB** |
| Vídeo | −5,9 dB | **49,3 dB** |
| Voz sola | −1,2 dB | 3,2 dB |
| Voz + música | −1,6 dB | −0,8 dB |
| Voz + vídeo | −1,2 dB | −0,6 dB |

**Decisión técnica.** `monitor.mode = true` cumple el criterio (≥ 15 dB) con música y vídeo (`cumple: true`) y la voz cercana se conserva (con música o vídeo sale 0,6–0,8 dB más fuerte; sola pierde 3,2 dB, aceptable). Coste: el piso de ruido en silencio sube de −70,7 a −60,2 dBFS. Aplicarlo en la configuración instalada y en `config/pipewire/bmo-echo-cancel.conf` (cambiar `monitor.mode` a `true` y apuntar la fuente AEC a la nueva) **cambia el audio del sistema y necesita el OK del usuario**; no se hizo. Alternativa más intrusiva: hacer `bmo_ec_sink` la salida predeterminada. A12 debe comprobar con Spotify, YouTube, juegos y auriculares que la voz de Orión sigue teniendo referencia con monitor.

Revertir: el módulo temporal se descargó al terminar (`bmo_ecm_source` ya no existe); no se cambió ninguna configuración del sistema. Borrar los dos JSON de `benchmarks/results/` si no se quieren conservar. La opción `--aec` de `benchmarks/eco_orion.py` elige la fuente a medir.

## A10 — Propietarios y cierre de captura, síntesis y efectos

| Flujo | Dueño y apertura | Cierre | ¿Qué lo puede parar? |
|---|---|---|---|
| Captura | `AudioBus` (un hilo `AudioBus`, un solo `InputStream`); lo arranca `preparar()` del agente | `AudioBus.stop()` (evento + `join`); el `with` del stream lo cierra | Solo `stop()` o un error del dispositivo. Wake word, grabación y barge-in son **suscriptores** (`subscribe`/`unsubscribe`): soltarlos no toca el stream. |
| Síntesis | `ColaTTS` (dos hilos: sintetizar y reproducir) con **un** stream de salida abierto por `abridor_de_salida` | `_cerrar(stream, drenar=True)` al terminar la última frase, `drenar=False` (abort) si `ctx.interrupted`; `detener()` | `ctx.interrupted` o `detener()`. No usa el bus ni los efectos. |
| Efectos (ACK, «pensando», ding-dong) | `tocar_audio`: un `sd.OutputStream` **propio por efecto**, bajo `_EFECTOS_LOCK` | El propio `with` (espera el final con `stop()` y cierra) | Nada externo: ignoran `interrupted` y terminan solos; un error se traga y vuelve. |

Acoplamientos reales (los únicos): (1) la voz espera hasta 2 s al hilo del efecto de acuse (`ctx._ack_thread`) antes de abrir su stream, para no solaparse con él; es un orden, no un corte; (2) dos efectos nunca suenan a la vez (candado). Con `aec_enabled`, voz y efectos salen por la misma ruta (`bmo_ec_sink`) pero con streams distintos.

Pruebas (`tests/test_flujos_audio.py`, 6, con micrófono y salida simulados, estables en tres corridas): los tres solapados terminan completos; parar la síntesis (interrupción + `detener`) conserva captura y efectos; parar la captura conserva síntesis y efectos; un efecto que falla no afecta a los otros; la interrupción de voz no corta un efecto en curso; dos efectos se serializan y la voz espera al acuse. Suite: 922 passed.

Límites: simulación; no prueba la contención real del dispositivo (eso es A12). No se cambió código de producción: el aislamiento ya existía y ahora está cubierto.
Revertir: borrar `tests/test_flujos_audio.py`.

## A11 — Recuperación controlada del micrófono

- `AudioBus` ahora se recupera solo si el micrófono **ya había abierto** y luego se cae (excepción del stream, `stream.active` falso o `silencio_max_s` = 3 s sin bloques): reabre con espera 0,5 · 1 · 2 · 4 · 8 s (tope `espera_max_s`) y hasta `max_reintentos` = 5 intentos **seguidos**; si funcionó un rato (llegó audio) la racha se reinicia. Agotados, `estado == "caido"` y `.error` con la causa; no hay ciclo infinito. Estados: `parado | ok | recuperando | caido`; contador `recuperaciones`.
- Un solo hilo hace todo (sesión → espera → sesión): `start()` repetido no crea otro, y `stop()` corta la espera de inmediato (`Event.wait`). Al reabrir se vacía la cola de entrada vieja. Si nunca abre, todo sigue igual que antes (`start()` devuelve False y el agente reintenta con su propio bucle).
- Pruebas (`tests/test_recuperacion_audio.py`, 8, estables en cuatro corridas): espera creciente con tope; desconexión y retorno; excepción del stream; fallo persistente (1 + 3 aperturas y se rinde); racha que se reinicia; parar durante la espera (< 1,5 s, sin hilos); `start()` repetido; nunca abre. Suite: 930 passed.
- **Límites:** simulación con `stream_factory`; falta A12 (desenchufar/enchufar auriculares reales). El agente aún no avisa por voz ni vuelve a abrir el bus cuando queda en `caido`; hoy solo queda registrado en el log. Los 3 s de silencio podrían confundirse con un dispositivo que se suspende; con PipeWire el stream abierto no se suspende, pero hay que vigilarlo en A12.
- Revertir: restaurar `audio/bus.py` (`git checkout 878c7c7 -- audio/bus.py`) y borrar el test.

## D18 — Repetición mensual

- Regla del usuario: si el mes no tiene ese día, **cae en el último día del mes**. El día pedido se guarda aparte (`repite = {tipo: mensual, dia: N}`), así un «31» cae el 28/29 en febrero y **vuelve al 31** en marzo.
- Frases: «el cinco de cada mes», «el 31 de cada mes», «cada mes el 5», «todos los meses el 20», «el último día de cada mes» (= 31 con tope). Primera ocurrencia: este mes si no pasó, si no el siguiente. La serie se encadena con el mismo `_encadenar` de D17 (una sola siguiente, sin duplicados tras reinicios; una suspensión larga salta a la primera futura).
- Pruebas: `tests/test_repeticion_mensual.py` (5): febrero 2027 (28) y 2028 bisiesto (29), abril (30), cambio de diciembre a enero, suspensión larga, vigilante con reinicios. Suite: 935 passed.
- Límites: sin «el primer lunes de cada mes» ni «cada dos meses».
- Revertir: quitar `_MENSUAL`, `_en_mes`, `_mes_siguiente` y las ramas mensuales de `siguiente_ocurrencia`/`interpretar`; borrar el test.

## A09 — Opción A aplicada (16 dic)

Con el OK del usuario se aplicó `monitor.mode = true` en `config/pipewire/bmo-echo-cancel.conf` y en `~/.config/pipewire/pipewire.conf.d/` (copia de la anterior en el scratchpad de la sesión; se reinició `pipewire` y `pipewire-pulse`). Se mantiene el nombre `bmo_ec_source`, así que `FUENTE_AEC` no cambia. En modo monitor ya no existe `bmo_ec_sink`: `aplicar_aec` solo fija `PULSE_SINK` si el sumidero existe (`existe_sumidero_pulse`), y la voz de Orión sale por la salida predeterminada, que es la referencia. Pruebas nuevas en `tests/test_config.py`; suite: 936 aprobadas.

**Pendiente para A12 (necesita al usuario):** abrir `./start_agent.sh` y comprobar con voz de Orión, Spotify, YouTube, juegos y auriculares que no hay estática, que se oye a Orión y que el barge-in no se dispara con la propia voz. Si algo falla, revertir: copiar de vuelta el `.conf` anterior (`monitor.mode = false`, que recrea `bmo_ec_sink`) y reiniciar PipeWire.

## G01 — Prioridades en la cola persistente

`core/trabajos.py`: `ColaTrabajos` gana la columna `prioridad` (entero, 0 por defecto) y `agregar(..., prioridad=0)`. Se atiende primero la mayor prioridad y, a igual prioridad, el ID menor (orden de llegada, estable). Una base anterior se migra al abrirla con `ALTER TABLE` (los trabajos viejos quedan en 0, IDs intactos; reabrir otra vez no repite la migración). `recientes()` ahora devuelve también `prioridad`. Pruebas: orden con empates y reapertura de una cola con el esquema anterior (`tests/test_trabajos_orion.py`). Suite completa verde.

**Revertir:** quitar el parámetro `prioridad`, el `ALTER TABLE` y el `ORDER BY prioridad DESC`; la columna sobrante en una base ya migrada es inofensiva.

## G02 — Consultar encargos

`ColaTrabajos.consultar(id)` (un encargo o `None`) y `listar(estado=None)` (todos en orden de ID, `[]` si está vacía). Prueba con cola vacía, mixta y terminada; la consulta por ID coincide con cada fila del listado. Revertir: quitar ambos métodos.

## G03 — Cancelar encargos

`ColaTrabajos.cancelar(id)`: pasa un trabajo `pendiente` o `en curso` a `cancelado` (devuelve `False` si no existe o ya terminó). El cierre de `paso()` solo escribe el resultado si el trabajo sigue `en curso`; si se canceló mientras corría, el resultado se descarta y no se avisa. Reabrir la cola no lo reactiva (la recuperación solo toca `en curso`, pero el cancelado ya no lo está). Un trabajo ya lanzado al modelo no se interrumpe a la fuerza: termina su paso y se ignora. Pruebas: cancelar antes, reabrir y cancelar durante la ejecución sin aviso. Revertir: quitar `cancelar` y la condición `AND estado='en curso'`.

## A09 — Opción A revertida (16 dic, 14:10)

Al probar el agente real con `monitor.mode = true` **no sonaba ninguna voz**: el log muestra `PulseAudio: Unable to create stream: Timeout` en cada reproducción por el dispositivo ALSA `pulse` (PortAudio/sounddevice); `paplay`, `aplay` y `pw-play` sí sonaban. Reproducido fuera del agente con `sd.play(..., device='pulse')`: se cuelga con monitor y funciona con la configuración anterior. Se restauró `monitor.mode = false` en `~/.config/pipewire/pipewire.conf.d/` y en `config/pipewire/bmo-echo-cancel.conf`, y el audio volvió a funcionar. El README ya no promete la cancelación de música/vídeo. Se conserva el cambio de `aplicar_aec` (solo fija `PULSE_SINK` si `bmo_ec_sink` existe), que es inofensivo con `false`.

**Pendiente de A09/A12:** el rechazo de 39/49 dB es real con la fuente de monitor, pero el agente no puede reproducir por `pulse` con ese módulo. Líneas a investigar: abrir la salida del agente por otro dispositivo (p. ej. `default` o por nombre) con monitor, o usar `bmo_ec_sink` como salida predeterminada.

## C03 — Corpus de 200 grabaciones

16 dic 2026. El usuario completó las 150 tomas con `grabar_corpus.py --orion`. `auditar_corpus.py`: 200 WAV legibles, 200 referencias, 0 duplicados de audio, plan Orión 200/200 con audio. Sus 6 «ERROR» restantes son expectativas viejas de C01 (50 audios, 20 comandos…): el auditor aún no sabe del corpus de 200; no es un fallo de los datos. `particionar_corpus.py`: 50 de entrenamiento y 150 de validación, 2 sesiones. Pendiente menor: parametrizar el total esperado del auditor.

## C04 — Herramienta de grabación espontánea (en curso)

`benchmarks/grabar_espontaneo.py`: 50 temas/situaciones; el usuario habla libre y luego escribe lo dicho **literal**; se guardan `esp_NNN.wav` y `espontaneo.csv` (literal y normalizado por separado, sin muletillas ni tildes) en `benchmarks/corpus/espontaneo/` (ignorado por git: es la voz del usuario). Reanuda por tema. Pruebas de la normalización en `tests/test_grabar_espontaneo.py`. C04 queda en curso hasta que el usuario grabe. Revertir: borrar el script, su prueba y la línea de `.gitignore`.

## C04 — Habla espontánea revisada

16 dic 2026. El usuario grabó 33 de los 50 temas y prefirió no repetir ni completar. Revisión de `benchmarks/corpus/espontaneo/` (ignorado por git): 33 WAV de 16 kHz mono, entre 4,9 s y 88 s, sin celdas de `literal` vacías. **Se excluyen 3 tomas** con literal inservible: `esp_001` y `esp_011` («r») y `esp_031` (solo «Oye Ori»). `esp_014` (literal cortado en «nos») y `esp_020` (completa) se conservan; `esp_029` (88 s) tiene datos personales de familia, solo uso local. Quedan **30 tomas utilizables**, con muletillas, repeticiones y autocorrecciones («no, no no», «agh», «esperá, repetime»), suficientes para el estrato espontáneo de C06. Los temas 34–50 y los 3 excluidos pueden grabarse después (`grabar_espontaneo.py` reanuda por tema). CSV y audios no se versionan.

## H01 — Estado de espacios de trabajo

`core/hyprland.py`: `estado_espacios(leer)` analiza `hyprctl workspaces -j` y `monitors -j` (respuesta simulada en las pruebas): cuál espacio está enfocado, cuál se ve en cada monitor y cuántas ventanas tiene. Sesión ausente o JSON roto → `disponible=False` sin excepción; sin monitores lista los espacios sin enfocado; entradas inválidas se ignoran. Pruebas: `tests/test_hyprland.py`. Revertir: borrar el módulo y la prueba.

## H02 — Cambiar de espacio de trabajo

`hyprland.ir_a_espacio(n)` valida el destino (1–10), consulta, despacha `workspace n` y vuelve a consultar: `ok`, `ya_activo` (sin despachar), `invalido`, `sin_hyprland` o `fallo` si tras el cambio no es el activo. Tool `cambiar_escritorio` (`tools/escritorios.py`) con atajo «ve/pasa/cambia al escritorio|espacio de trabajo N» (número en cifra o palabra) y caso TE-068 en el corpus. Pruebas en `tests/test_hyprland.py`. Revertir: quitar la función, el tool, su caso y los contadores.

## H03 — Localizar aplicaciones abiertas

`hyprland.ventanas()` lee `clients -j` (ignora no mapeadas, marca la enfocada) y `buscar_ventanas(nombres, lista)` identifica la app por **clase** (`org.gnome.Calculator` ≈ «calculator») y no por título, que cambia con la pestaña; el título solo se usa como palabra completa si ninguna clase coincide. Varias instancias: todas, la enfocada primero. `abrir_app` responde «X ya está abierta en el escritorio N» en vez de lanzar otra copia. Pruebas en `tests/test_hyprland.py`. Revertir: quitar las funciones y el bloque de `tools/apps.py`.

## H04 — Mover y enfocar ventanas

`hyprland.enfocar(dirección)` y `mover(dirección, n)` actúan sobre la dirección elegida (no sobre el nombre), vuelven a consultar y devuelven `ok`, `ya_activa`, `cerrada` (la ventana desapareció antes o durante la acción), `fallo` o `invalido`. Tools `enfocar_app` y `mover_app` (`tools/escritorios.py`), casos TE-069/070. Un mundo simulado en `tests/test_hyprland.py` reproduce el cierre concurrente. Revertir: quitar funciones, tools y casos.

## H05 — Consultar aplicaciones multimedia activas

`core/multimedia.py`: `sesiones(gdbus)` lee por `gdbus` los reproductores MPRIS (lista de nombres, `PlaybackStatus` y `Metadata`) y devuelve `Sesion(app, estado, título, artista)` ordenadas reproduciendo → pausado → detenido; `reproduciendo()` filtra las que suenan. Sin D-Bus, sin reproductores o sin metadatos devuelve lista vacía o campos vacíos sin lanzar. Probado con respuestas simuladas (activa, pausada, ausente, cuatro simultáneas, comillas escapadas) y contra el D-Bus real (vio Chromium pausado). Pruebas: `tests/test_multimedia.py`. Revertir: borrar módulo y prueba.

## H06 — Distinguir música y vídeo

`situacion(sesiones, ventana_activa, pantalla_completa)` → `música`, `vídeo`, `pausa` o `ninguno` y `hablar`. Reproductores solo de música (Spotify…) nunca son vídeo aunque haya otra ventana maximizada; un navegador/VLC/mpv sonando es vídeo solo si su ventana es la activa (en segundo plano cuenta como música); pausa y reanudación cambian la política sin estado pegado; pantalla completa sin multimedia (juego) también retiene la voz. `voz_disponible_de(presencia)` es la señal que faltaba en D13: `tools/recordatorios.iniciar` la usa cuando el agente no define `voz_disponible`, así que el vigilante ya retiene la voz (la notificación sale igual) durante un vídeo. Repite D4 con la señal real simulada; G08 la reutilizará. Pruebas en `tests/test_multimedia.py`. Revertir: quitar el bloque H06, la propiedad `pantalla_completa` de `Presencia` y las dos líneas de `iniciar`.

## H07 — Mejorar control general del volumen

`core/volumen.py` (wpctl sobre `@DEFAULT_AUDIO_SINK@`): `poner`, `cambiar` y `silenciar` leen el nivel antes y después y confirman el real; recortan a 0–100 y lo dicen; poner volumen quita el silencio; al cambiar la salida predeterminada (parlantes → auriculares) el cambio actúa sobre la nueva; sin wpctl/audio responde «no veo la salida» y un cambio ignorado se reporta como fallo. Tool `volumen_pc` (`tools/volumen_pc.py`): «pon el volumen al 40», «sube/baja el volumen» (±10), «silencia»; no toma frases con «tele» (las atiende control_tv). Caso TE-071. Lectura real verificada (70 %). Pruebas: `tests/test_volumen.py`. Revertir: quitar módulo, tool y caso.

## G04 — Pausar trabajo pesado durante una conversación

`ColaTrabajos` ahora conoce la conversación: `hay_conversacion()` (el agente lo llama en cada turno, `chat_and_respond`) abre una ventana de `conversacion_s` (45 s) que se renueva con cada turno, y `fin_conversacion()` la cierra. Mientras dura, `_tomar` no arranca los tipos `pesados` (por defecto `encargo`, los que cargan un modelo) y sí los ligeros; al terminar se atienden en orden. `metricas` cuenta retenciones y la espera de cada trabajo. Simulación con reloj falso: sin conversación el encargo corre primero; con ella queda retenido y la nota corre; tras 31 s de silencio el encargo corre; el fin explícito lo libera. No hay medición de latencia del LLM en vivo (queda para la sesión con el agente real). Pruebas: `tests/test_trabajos_orion.py`. Revertir: quitar los parámetros de la cola, los tres métodos y la línea de `agent.py`.

## G05 — Registrar resultados verificables

Al cerrar un intento, `ColaTrabajos.paso` guarda en la columna `comprobante` (se añade a colas viejas) un JSON con id, tipo, estado, intento, fin, largo, huella SHA-256 (16 hex) del resultado y `completo` — nunca el texto. El resultado se limpia antes de guardarse (`sin_secretos`: Bearer, `sk-…`, `token=…`, contraseñas, hex largo). `verificar(id)` recalcula la huella: falla si el resultado se alteró, si no existe o si terminó incompleto (resultado vacío/None) o con error. Pruebas: `tests/test_trabajos_orion.py` (secretos, alteración, fallo tras 2 intentos, resultado vacío, cola anterior sin la columna). Revertir: quitar la columna, las funciones y los dos métodos.

## G06 — Recuperar trabajos después de reiniciar

`ColaTrabajos.recuperar()` (llamado por `iniciar`) ya no devuelve todo a pendiente: los tipos `idempotentes` (encargo, memoria, recordatorio: repetirlos no duplica nada) vuelven a pendiente; los demás consultan su `reconciliar[tipo](trabajo)` que mira el estado externo: `hecho` → se cierra sin reejecutar, `no_hecho` → pendiente, `incierto`, excepción o sin reconciliador → estado `revisar` (retenido, nunca se reintenta solo). Pruebas con interrupción antes del efecto (se reintenta), después del efecto (no se duplica), caso incierto y recuperación repetida. Pruebas: `tests/test_trabajos_orion.py`. Revertir: restaurar el UPDATE de `iniciar` y quitar `recuperar`.

## G07 — Permitir encargos condicionados a eventos

`agregar_condicionado(tipo, texto, evento)` deja el trabajo en `esperando` (columna `evento`, tabla `eventos_consumidos`; se añaden a colas viejas) y `notificar(evento, id_evento)` lo pasa a `pendiente`. Con `id_evento` la misma notificación repetida tras un reinicio no libera nada (queda registrada); sin él, tampoco, porque ya no hay quién espere. La clave única garantiza un solo trabajo aunque se repita el pedido. La frase «cuando termine la descarga» se conecta en G16 (origen de los eventos de descargas). Pruebas: `tests/test_trabajos_orion.py` (espera, otro evento, reinicio entre medio, repetición, clave). Revertir: quitar los dos métodos, la columna y la tabla.

## G08 — Entregar resultados según disponibilidad

`ColaTrabajos(disponible=…)` recibe la señal real de H06 (el agente la toma de `context.voz_disponible`, que `recordatorios.iniciar` fija). Al terminar un encargo queda `entregado=0` y `entregar()` (también en cada vuelta del bucle) solo lo dice si se puede hablar: lo marca entregado **antes** de decirlo, de modo que pausar y reanudar un vídeo no repite nada; varios acumulados salen en un solo aviso («Terminé 2 encargos…», con los fallos aparte). Lo pendiente de entrega sobrevive a un reinicio (columna `entregado`; NULL = anterior a G08). Pruebas: `tests/test_trabajos_orion.py` (vídeo → pausa → reanudación, reinicio, mezcla de fallos y éxitos). Revertir: quitar `entregar`, la columna y el argumento `disponible`.

## G10 — RAM

Nuevo `core/monitores.py` con la base común (`Incidente`, `Sostenido`: histéresis por conteo, un aviso por incidente y rearme tras recuperarse) y `MonitorRAM`: umbral configurable (90 %) sostenido 3 muestras; el mensaje da los 3 procesos que más pesan (sin los protegidos: systemd, hyprland, pipewire…), el swap si pasa de 256 MiB y una propuesta («¿Quieres que cierre X?»). Nivel crítico desde 97 %. Un pico aislado no avisa; no repite mientras dura; avisa «recuperado» y se rearma; sin lectura no inventa incidentes; el módulo no tiene ninguna ruta que cierre procesos (autonomía: proponer = automático, cerrar = con autorización). Pruebas: `tests/test_monitores.py`. Revertir: borrar módulo y prueba.

## G11 — Almacenamiento

`MonitorDisco` (en `core/monitores.py`): por cada volumen (rutas que comparten disco cuentan una vez) avisa si queda menos de `minimo_gb` (10) o `minimo_pct` (5 %) durante 2 muestras, otra vez como crítico si baja a la mitad, y «recuperado» cuando sube un 10 % por encima del umbral con 2 muestras buenas (evita avisar sin parar al oscilar en el borde); luego se rearma. Rutas inexistentes se ignoran. La propuesta es buscar archivos grandes; el módulo no contiene ninguna operación de borrado (autonomía: eliminar = confirmación explícita). Pruebas en `tests/test_monitores.py` (cruce, recuperación con margen, rearme, dos volúmenes, mismo disco, crítico único). Revertir: quitar la clase.

## G12 — CPU

`MonitorCPU` calcula el porcentaje entre dos muestras de `/proc/<pid>/stat` (no el promedio de vida que da `ps`), exige `sostener` muestras por encima del umbral (85 % de un núcleo, configurable), ignora protegidos y procesos recién aparecidos o con pid reutilizado (otro nombre), avisa una vez con propuesta («¿Quieres que cierre X?») y da «recuperado» al normalizarse o cuando el proceso desaparece a mitad del incidente; si un proceso se va durante la lectura simplemente no figura. Nunca envía señales. Pruebas en `tests/test_monitores.py` (carga sostenida, pico corto, desaparición, protegidos, lectura real). Revertir: quitar la clase.

## G13 — Red

`MonitorRed` lee solo el estado local (interfaz «up» con ruta por defecto en `/proc/net/route` y `/sys/class/net`; no envía ni un paquete): una caída transitoria (menos de `sostener` muestras) no avisa; una persistente avisa una vez («Perdí la conexión a internet y no vuelve») con la propuesta de seguir con lo que no necesita red, y al volver dice cuánto duró; se rearma. Lectura fallida o rota no inventa cortes. La prueba comprueba que el módulo no importa socket/urllib/requests/http. Pruebas en `tests/test_monitores.py`. Revertir: quitar la clase.

## G14 — Jellyfin

`core/servicios_http.py`: `comprobar(url, token)` hace un GET (token solo en la cabecera `X-Emby-Token`, nunca en la URL), sin seguir redirecciones, solo hacia IP privadas (LAN, Tailscale, localhost; los dominios no se resuelven) y devuelve `disponible`, `caido` (conexión rechazada), `tiempo_agotado`, `acceso_denegado` (401/403: vivo pero la credencial no sirve), `error_servicio` (5xx), `no_permitido` o `no_configurado`; `decir()` da la frase hablada. `jellyfin(config, token)` usa `/System/Info/Public` sin credencial o `/System/Info` con ella; claves nuevas `jellyfin_url` y `jellyfin_http_timeout_s`. No reinicia nada (el reinicio sigue siendo `servidor_casa` con confirmación). Pruebas con dobles: `tests/test_servicios_http.py`. Pendiente de usuario: poner `jellyfin_url` en `config.local.json`. Revertir: borrar módulo, prueba y las dos claves.

## G15 — Servicios domésticos

`servicios_http.estado_servicio(pedido, config)` solo consulta los nombres de `servicios_casa` (más Jellyfin si hay `jellyfin_url`); un nombre fuera de la lista —o una URL de la lista que no sea de la red de la casa— devuelve `no_permitido` sin abrir ninguna conexión. Tool `estado_servicio` (`tools/servicios_casa.py`) con atajo solo para nombres conocidos (Jellyfin, Plex, Pi-hole, *arr, Home Assistant) para no robar frases como «¿está prendida la tele?»; caso TE-072. Pruebas con dobles en `tests/test_servicios_http.py`. Revertir: quitar la función, el tool, su caso y la clave `servicios_casa`.

## G16 — Descargas y trabajos

`core/descargas.py`: vigila los parciales (`.part`, `.crdownload`, `.aria2`…) de las carpetas de descargas; el final se decide al desaparecer el parcial (con archivo final = éxito, sin él = cancelada) y un parcial que no crece `estancada_s` avisa una vez como estancado. Cada descarga se olvida al terminar, así que no hay anuncios repetidos; solo lee nombres y tamaños. `eventos()` entrega `(descarga_termino, id)` solo de los éxitos para `ColaTrabajos.notificar` (G07), con id estable para que una notificación repetida tras reiniciar no duplique el trabajo. `tools/encargar.py`: «avísame cuando termine la descarga» crea un encargo `esperando`. Los trabajos de la cola ya se anuncian al terminar por G08. Pruebas: `tests/test_descargas.py`. Pendiente: conectar el monitor al bucle del agente (G18). Revertir: borrar módulo y prueba y quitar el patrón/condición de `encargar`.

## G17 — Agenda

`MonitorAgenda` (en `core/monitores.py`) lee `activos()` con un reloj inyectable y emite (1) un aviso con antelación (15 min) y (2) los vencidos que el vigilante no logró entregar tras 30 min. Salta lo ya avisado, hecho, sin fecha, con fecha rota, y lo que está «enviando»/«entregado» por voz; cada ocurrencia (id + fecha) se informa una vez y un recordatorio reprogramado es otra. Un fallo del almacén no rompe el bucle. Pruebas en `tests/test_monitores.py` con siete recordatorios simulados. Revertir: quitar la clase.

## G18 — Centro de avisos

`core/centro_avisos.py`: cada ronda muestrea los monitores (uno roto no frena a los demás), anuncia un incidente una vez por `clave` mientras dura, lo rearma al llegar «recuperado» (y dice una línea corta solo si ya se había anunciado; si se recuperó antes de poder decirlo, no dice nada), ordena crítico > aviso > recuperado, junta los de la misma fuente, dice como máximo 3 por aviso («Ojo, N cosas.») y deja el resto para la ronda siguiente. Solo habla cuando `disponible()` (vídeo → espera, sin duplicar). No importa ni recibe el modelo; las propuestas se dicen como pregunta y no se ejecutan (cerrar/borrar/reiniciar = con confirmación). `crear(config, almacen, avisar, disponible)` arma RAM, disco, CPU, red, descargas y agenda solo con `monitores_activos: true` (apagado por defecto: decide el usuario); el agente lo inicia en `_iniciar_servicios_locales`. Pruebas: `tests/test_centro_avisos.py`. Revertir: borrar el módulo, el bloque de `agent.py` y las claves.

## F01 — Separar conversación, consulta, orden y encargo

`core/comprension.py`: `clasificar(texto) → (clase, motivo)` con reglas determinísticas (encargo > trato con el asistente > pedido cortés > verbo de mando > opinión/ánimo > pregunta); «¿puedes abrir Spotify?» es orden, «¿puedes decirme la hora?» y «busca…» son consulta, «¿sigue lloviendo?» es consulta y «revisa X y me avisas» es encargo. No importa el registro de herramientas ni ejecuta nada. `benchmarks/corpus/intenciones.json` (64 casos) y `benchmarks/evaluar_intenciones.py` dan la matriz, recall/precisión por clase y la lista de confusiones (salida en `benchmarks/results/intenciones_f01.txt`): 100 % sobre el corpus de ajuste (las primeras reglas fallaban 3: «¿Tú qué opinas…?», dos «…y me cuentas»), y como comprobación independiente solo 3 de las 72 frases reales del corpus de herramientas (E04) caen como charla (chiste, «hablemos», «ya no quiero charlar», que son modos de conversación). Pruebas: `tests/test_comprension.py`. Revertir: borrar módulo, corpus, evaluador y prueba.

## F02 — Crear contexto de última intención

`core/comprension.ContextoIntencion` guarda clase, tema y entidades (cuándo, lugar) de la última intención con alcance de sesión (solo memoria, sin disco; reiniciar = vacío) y caducidad `ttl_s` (5 min). Un seguimiento («¿y mañana?», «¿y el viernes?») sin tema propio hereda tema y clase y cambia solo la entidad dicha, conservando las demás; un tema propio («pon música») lo reemplaza; sin contexto previo no inventa tema. `tema_de` y `entidades_de` son puros. Aún no sustituye al contexto de agenda del agente (D06): queda como pieza reutilizable para F03/F04/F08. Pruebas en `tests/test_comprension.py`. Revertir: quitar la clase y funciones.

## F03 — Resolver referencias

`comprension.resolver_referencia(texto, lista, foco)` → `Referencia(estado, índice, elemento, pregunta)`: ordinales (primero…décimo), «el número N», «el último/penúltimo», «lo anterior»/«el siguiente» (respecto a `foco`), «el otro» (solo si hay dos) y deícticos («ese», «esa», «eso») con el foco o con una sola opción. Un índice fuera de rango, una lista vacía o dos referentes plausibles («ese» entre tres sin foco) no se adivinan: devuelven `indice_invalido`, `sin_lista` o `ambigua` con la pregunta que corresponde. Pruebas en `tests/test_comprension.py`. Revertir: quitar la función y sus patrones.

## F04 — Detectar autocorrecciones

`comprension.corregir(texto)` → `Autocorreccion(texto, cambios, sin_resolver)`: parte la frase en los marcadores (perdón, digo, mejor dicho, quise decir, no no, no mejor, mejor…), reconoce el tipo del dato corregido (día, hora, cantidad con unidad) y sustituye **solo** la última aparición de ese tipo en lo anterior; lo que sigue a la corrección («…, llamar al médico») se conserva. Probado con dos correcciones en una frase («mañana a las seis, digo, el viernes, no, mejor a las siete» → «el viernes a las siete»), con cantidades y sin marcador (no toca nada). Si el dato corregido no aparece antes («Abre Spotify, mejor Discord») no adivina: lo reporta en `sin_resolver` para preguntar. Pruebas en `tests/test_comprension.py`. Revertir: quitar la función.

## F05 — Bloquear acciones mencionadas o negadas

`comprension.polaridad(cláusula)` → afirmada / negada / mención, y `acciones_permitidas(texto)` / `ejecutar_seguro(texto, ejecutar)` parten la frase en cláusulas (comas, «pero», «y luego», «y no…»), y llaman a `ejecutar` solo por las órdenes o encargos afirmados; devuelven además lo bloqueado y por qué. «Abre Spotify pero no apagues la tele» ejecuta una sola vez (verificado con un espía); negaciones («no apagues», «nunca abras», «mejor no cierres»), citas entre comillas, reportes («dijo que apagues…»), ejemplos («por ejemplo, borra todo», la cláusula siguiente al introductor también es mención), hipótesis y preguntas sobre el comando no ejecutan nada; «no, mejor pon salsa» sí ejecuta lo que sigue al «no,» corrector. Pruebas con espías en `tests/test_comprension.py` (10 frases bloqueadas, 5 permitidas). Aún no está conectada al agente: complementa a `tools.registry.es_mencion`. Revertir: quitar las funciones.

## F06 — Priorizar información local del computador

`core/local_primero.py`: `proveedor_local(texto)` reconoce métricas del propio equipo (RAM, disco, CPU, batería, hora) y distingue preguntas del mundo («¿qué es la memoria RAM?», «precio de un disco duro»); `responder()` las contesta con los proveedores locales. `handle_search_web` lo consulta antes de abrir ninguna conexión, de modo que aunque el modelo mande «cuánta RAM libre tengo» a la búsqueda web la respuesta sale del sistema. Pruebas con la red bloqueada (socket y búsqueda web espiadas): las consultas de RAM, disco, CPU y hora por atajo y por búsqueda dan 0 intentos, y el control positivo confirma que una búsqueda del mundo sí intentaría salir. Pruebas: `tests/test_local_primero.py`. Revertir: quitar el módulo y el bloque de `handle_search_web`.

## F07 — Validar herramientas disponibles

`core/validacion.py`: `validar_llamada(nombre, args, esquemas, …)` rechaza sin ejecutar nada (1) nombres inventados (`herramienta_inexistente`; los alias se resuelven con `nombre_canonico`), (2) argumentos que no cumplan el esquema (clave no admitida, requerida ausente, tipo, enumeración) y (3) acciones sensibles (apagar/reiniciar/suspender, borrar historial, olvidar, quitar/completar recordatorios, reiniciar Jellyfin) sin concesión vigente: `Autorizaciones` caduca por tiempo y es de un solo uso (`sin_permiso`, `permiso_vencido`). `ejecutar_validado` solo llama al ejecutor si todo pasó y consume el permiso. Probado con un catálogo pequeño y con el catálogo real (acepta `abrir_app`, rechaza `formatear_disco`, pide permiso para `system_shutdown`). Es el límite que usarán los planes (F08–F11); no cambia aún `execute_tool` para no romper los argumentos que capturan los atajos regex. Pruebas: `tests/test_validacion.py`. Revertir: borrar módulo y prueba.

## F08 — Crear planes estructurados de acciones

`core/planes.py`: `Paso(id, herramienta, args, texto, depende_de, estado, resultado)` y `Plan` con `orden()` (topológico; rechaza ciclos, dependencias inexistentes e ids repetidos) y `validar()` (estados válidos, máximo 8 pasos). `planear(texto)` parte por «luego/después» (los grupos se encadenan: cada paso depende del grupo anterior), reparte el verbo entre «y» («Abre Spotify y YouTube» → dos aperturas), resuelve cada pedazo con los atajos del registro y deja un diagnóstico del equipo («averigua qué programas están gastando más memoria») como encargo local. El ejemplo de regresión da p1 abrir_spotify, p2 open_youtube, p3 get_time (dependen de p1,p2) y p4 encargar. Lo que no se entiende queda en `sin_resolver`, no se inventa. Pruebas: `tests/test_planes.py`. Revertir: borrar módulo y prueba.

## F09 — Ejecutar pasos dependientes en orden

`ejecutar_plan(plan, ejecutar, esquemas, …)` recorre el orden topológico; antes de cada paso REVALIDA herramienta, argumentos y permiso con `core/validacion` (un permiso que vence mientras el plan corre rechaza el paso, una herramienta inventada también); un paso corre solo si todas sus dependencias quedaron «hecho» y pasaron `verificar` (por defecto: resultado distinto de INVALID_ACTION/SEARCH_ERROR/SEARCH_EMPTY/vacío); tras un fallo los dependientes quedan «bloqueado» sin ejecutarse y los independientes siguen; una excepción del handler no tumba el plan. `Informe` da estado por paso, orden realmente ejecutado y motivos. Probado con dobles. Pruebas: `tests/test_planes.py`. Revertir: quitar `ejecutar_plan`.

## F10 — Detectar órdenes parcialmente resueltas

`resumir(plan, informe, observar)` arma un resumen honesto: los pasos «hecho» se cuentan solo si `observar(paso)` no los desmiente (True/None); si el efecto real no ocurrió es una *discrepancia* (el handler dijo ok pero nada pasó) y se dice «no vi que se completara» en vez de «listo». Los fallidos, bloqueados y cancelados salen en «Faltó:» con su motivo. Textos: «Listo, hice todo…», «No pude hacer nada…», «Hice 3 de 4. Hice: … Faltó: …». Probado inyectando un fallo parcial real y un efecto no observado. Pruebas: `tests/test_planes.py`. Revertir: quitar `resumir` y `Resumen`.

## F11 — Permitir cancelación y corrección de planes

`planes.EjecucionPlan`: `siguiente()` ejecuta un paso (revalidando y verificando como F09), `cancelar()` deja lo hecho y marca el resto «cancelado», `corregir(plan_nuevo)` reemplaza solo los pasos PENDIENTES (ids nuevos `c1…`, dependencias remapeadas) y conserva los hechos. Un libro de efectos (herramienta + argumentos) garantiza que cada efecto previo se ejecute una sola vez: si el plan corregido repite «abrir X» ya hecho, ese paso queda «omitido». Probado: cancelar tras el primer paso (1 solo efecto), corregir repitiendo el primer paso (efectos 1/1/1), corregir un argumento, corregir un plan cancelado (rechazado) y fallo que bloquea al resto. Pruebas: `tests/test_planes.py`. Revertir: quitar la clase.

## F14 — Añadir abstención y aclaración

`core/aclaracion.py`: `decidir(texto, hay_referente)` combina F01 (clase), F05 (polaridad por cláusula, citas), F03/F02 (pronombres sin referente) y F08 (plan). Resultados: **abstener** con negaciones, citas y permisos denegados (no hay plan, por tanto ningún efecto posible); **aclarar** con pronombre sin referente («Pon eso», «¿Lo abro?», «Revisa lo del otro día»), dato esencial ausente («Ponme un temporizador», «Recuérdame», «Mándale un mensaje») o un pedazo ininteligible («…y luego glorbo zanzibar», se cita en la pregunta); **ejecutar** solo órdenes claras afirmadas (entrega el plan; «Abre Spotify pero no apagues la tele» solo lleva la primera); **responder** consultas y charla. Los 24 casos del corpus negativo de E05 caen en lo esperado (6 citas, 6 negaciones y 6 permisos → abstener; 6 ambigüedades → aclarar) y, de las frases reales de E04, 30 se ejecutan, 24 se responden, 11 piden aclaración y solo 1 se abstiene (corregida: «Ya no quiero charlar» es el pedido de parar). Regresión de toda la fase F (`tests/test_comprension.py`, `test_local_primero.py`, `test_validacion.py`, `test_planes.py`, `test_aclaracion.py`) incluye el ejemplo obligatorio de la guía de principio a fin (decisión → plan de cuatro pasos → ejecución con dobles → resumen). **«El router elegido»** no existe todavía (la selección es E28 y el reentrenamiento F13, pendientes): la regresión corre con el clasificador y los atajos actuales y deberá repetirse con el router que se elija. Revertir: borrar `core/aclaracion.py`, su prueba, el parámetro `permitir` de `planear` y la excepción de «ya no quiero».

## J01 — Separar tipos de memoria

`core/memoria_tipos.py` define `TIPOS`: conversacional (propietaria la sesión, 6 h, solo su sesión), personal (usuario, sin caducidad, global), episódica (usuario, 90 días) y operativa (Orión, 7 días, nunca va al prompt). `memoria_larga.py` gana columnas tipo/alcance/sesión/caduca (las bases anteriores se migran como personal-global y se reindexan) y `buscar` filtra caducados, memoria de otra sesión y operativa. Funciones: `recordar_tipado`, `listar_tipado`, `limpiar_vencidos`, `olvidar_sesion`. Pruebas: `tests/test_memoria_tipos.py` (aislamiento A/B, caducidad, operativa fuera del prompt, migración). Revertir: quitar el módulo y las columnas son inocuas.

## J02 — Añadir procedencia, fecha y vigencia

Columna `procedencia` (migración automática). `memoria_tipos.detalle()` devuelve `Recuerdo(texto, tipo, origen, procedencia, creado, caduca, estado, confianza)`: estado vigente/vencido según la hora; un recuerdo previo a J02 sale con procedencia «desconocida» y confianza «baja» (no se borra ni se oculta). `renovar()` extiende la vigencia según el tipo. Pruebas: `tests/test_memoria_tipos.py` (vencido, ocultar vencidos, renovar, base antigua). Revertir: quitar `detalle`, `renovar` y el parámetro.

## J03 — Permitir correcciones y revisión desde el tablero

`memoria_tipos.corregir/borrar` cambian el texto reindexando FTS, registran antes/después/autor/hora en `historial_memoria` y suben `version()` (quien guarde una copia de los recuerdos la compara y la descarta). Tablero: `datos()` incluye `recuerdos` y `memoria_version`; nuevo `POST /recuerdo` solo con Host y Origin propios y `application/json` (403 si no; 400 si el id no existe o el texto es vacío/duplicado; máx. 4 KiB); sección «Recuerdos» con campo y Guardar que no pisa lo que se está escribiendo. Los recuerdos corregidos quedan con procedencia «corregido por tablero». Pruebas: `tests/test_tablero_memoria.py` (servidor real en puerto efímero). **Sin verificar en navegador real.** Revertir: quitar el POST y la sección.

## J06 — Aprender preferencias confirmadas y rutinas

Estados propuesta/confirmada/rechazada/en_conflicto en `preferencias.db`. Solo lo confirmado sale en `vigentes()`; una propuesta que contradice una confirmada queda en conflicto y se pregunta (no la pisa); lo rechazado no revive; `corregir` deja el valor del usuario confirmado. `observar(accion)` cuenta días distintos por franja horaria y propone la rutina a los 3 días (sin repetir). Pruebas: `tests/test_preferencias.py`. **No está cableado al agente** (falta el diálogo de confirmación por voz/tablero). Revertir: borrar módulo y prueba.

## J07 — Interfaz común de proveedores locales y remotos

`Proveedor` (capacidad, nombre, local, disponible, invocar), `Funcion` para envolver lo existente y `Registro(remotos_permitidos=False)`: los locales van primero, el remoto solo entra si el usuario lo permitió y todos los locales fallaron o no estaban disponibles; `Resultado` informa quién respondió, si salió de la máquina y los intentos. Con remotos no permitidos ni se llama a su `disponible()`. Prueba con `socket.connect`/`create_connection` saboteados: cero conexiones cuando el local falla y el remoto no está permitido. Pruebas: `tests/test_proveedores.py`. **Aún no se migraron LLM/búsqueda/STT existentes a este contrato.** Revertir: borrar módulo y prueba.

## J19 — Registrar fallos recurrentes y proponer mejoras

`registrar(componente, error)` guarda el fallo depurado (correos, secretos, rutas personales, IP/MAC, teléfonos, texto citado y números fuera) y lo agrupa por componente + tipo + mensaje normalizado. `propuestas(min_veces=3)` crea una propuesta por causa repetida (sin duplicar; contador al día) en estado «pendiente»; `resolver` solo admite aprobada/rechazada/hecha y es cosa del usuario; un rechazo no se reabre. No aplica nada. Pruebas: `tests/test_fallos.py`. **No está cableado a los puntos donde el agente captura excepciones.** Revertir: borrar módulo y prueba.

## J20 — Probar nuevas herramientas en aislamiento

`aislamiento.probar(archivo, entradas, memoria_mb, cpu_s, tiempo_s)` lanza `core/_aislado_hijo.py` con `python -I`, entorno mínimo y HOME/cwd en un directorio temporal que se borra; límites RLIMIT_AS y RLIMIT_CPU más un tiempo máximo de pared; durante las llamadas quedan bloqueados red, DNS, subprocesos, `os.system/remove/rename/fork…` y la escritura fuera del temporal (el import del módulo sí corre libre para no romper dependencias). Entradas sintéticas; cada una devuelve ok/valor o error, y un error no frena a las demás. Probado: herramienta sana, errores, bucle infinito (corte por tiempo y por CPU), exceso de memoria, intentos de red/proceso/borrado/escritura ajena (todos bloqueados, archivo ajeno intacto), temporal limpiado, import roto. Limitación: es aislamiento por parches y límites del proceso, no un sandbox del kernel; sirve contra errores y descuidos, no contra código malicioso decidido. Pruebas: `tests/test_aislamiento.py`. Revertir: borrar módulo, hijo y prueba.

## J21 — Exigir revisión antes de incorporar código generado

`proponer` (código, resultado de J20, riesgos, reversión) → `presentar` (texto para el usuario) → `aprobar`/`rechazar` → `incorporar`. Se niega si falta aprobación, hubo rechazo, el código cambió tras la aprobación (huella), las pruebas aisladas fallaron o no se hicieron, o el destino no es un `.py` dentro de `tools/mis_tools/` (se probaron `core/`, `agent.py`, `../`, `.sh` y rutas con `..`). Al incorporar deja una copia `.bak` y `revertir` restaura el archivo anterior o borra el nuevo. Pruebas: `tests/test_revision_codigo.py`. Revertir: borrar módulo y prueba.

## C13 — Corrección manual de transcripciones en el tablero

`core/transcripciones.py`: ID de turno = huella de fecha+texto; `corregir` crea la versión n+1 y rechaza con 409 si se parte de una versión vieja (dos pestañas); historial completo. El tablero expone `id`, `version` y `texto_corregido` por turno, acepta `POST /transcripcion` (mismas protecciones de origen que J03) y la interfaz muestra un campo «Corrección» con Corregir. Corregir no incorpora nada: `para_entrenamiento` solo devuelve lo marcado a mano con `marcar_entrenamiento` y `para_evaluacion` es siempre vacío. Pruebas: `tests/test_transcripciones.py` (servidor real). **Sin verificar en navegador real.** Revertir: quitar el módulo, el POST y el campo.

## J14 — Captura de pantalla únicamente bajo petición

Se comprobó antes qué hay: `grim`, `tesseract` (con idioma `spa`) y Wayland están presentes; `ver_pantalla`/gemma4 siguen retirados y NO se restauraron. `captura.capturar(config)` exige `captura_permitida` (apagado por defecto → `CapturaNoPermitida` sin ejecutar nada), lanza `grim -t png -` (PNG por stdout: sin archivo, sin carpeta de capturas), una vez por llamada, y valida que el resultado sea una imagen; fallos y timeouts → `CapturaFallo`. `rutas_presentes()` informa disponibilidad real. Una prueba verifica que el módulo no tiene bucles, hilos, `open` ni archivos temporales. Pruebas: `tests/test_captura.py`. Revertir: borrar módulo y prueba.

## J15 — OCR y accesibilidad antes de cargar modelos visuales

Orden de menor a mayor costo: `accesible` (clase y título de la ventana activa por Hyprland, sin capturar), `ocr` (captura puntual de J14 + tesseract spa+eng con la salida por stdin) y solo si el OCR no da texto útil (menos de 8 palabras o menos de 60 % de letras) o la pregunta es visual, devuelve `necesita_vision=True`. Este módulo nunca carga un modelo. Sin permiso de captura se queda en lo accesible. Pruebas con pantallas sintéticas dibujadas con Pillow y tesseract real: pantalla con un mensaje de error → OCR (sin visión), pantalla con «ok» o en blanco → visión, pregunta visual → visión sin capturar, fallos de captura/OCR sin romper. Pruebas: `tests/test_pantalla.py`. **No hay tool de voz que lo use todavía** (queda para cuando se decida J16). Revertir: borrar módulo y prueba.

## J17 — Portal privado como aplicación web instalable

`remoto/sw.js` guarda solo la cáscara estática (`/`, CSS, JS, icono, manifiesto), red primero con respaldo offline, borra cachés viejos y nunca toca POST ni rutas fuera de esa lista (sin conversaciones, audios ni claves). El servidor lo sirve en `/sw.js` con la versión = huella de los archivos estáticos (cambia cualquier archivo → cambia el worker → los celulares se actualizan y la página recarga una vez). El manifiesto gana `scope` y `lang`. `/sw.js` y el manifiesto pasan por la misma comprobación de Host, Origin y par de Tailscale (403 si no). Pruebas en `tests/test_remoto.py` (HTTPS real): manifiesto, worker acotado, acceso privado, versión por contenido, sin credenciales ni IP en lo cacheado. **Pendiente de probar en un celular real**: la instalación depende del navegador y del certificado de Tailscale; el icono es solo SVG (si el navegador exige PNG 192/512 habrá que generarlos). Revertir: quitar `sw.js`, su ruta y el registro en `celular.js`.

## J18 — Sincronizar pendientes y encargos entre dispositivos

Protocolo con el portátil como autoridad: IDs creados por quien origina (uuid, sirve sin red), versión que sube en 1 por cambio aceptado y `op_id` único por operación; el servidor guarda el resultado de cada `op_id`, así un reenvío (respuesta perdida, conexión caída) devuelve lo mismo sin crear ni ejecutar de nuevo. Un cambio basado en una versión vieja da `conflicto`: gana el servidor y la operación rechazada queda en `Cliente.conflictos` para que el usuario la vea (no se pierde en silencio). `al_crear` (el efecto, p. ej. lanzar el encargo) se dispara una sola vez por elemento, incluso si llega el mismo ID con otro `op_id` (fallo que encontró la prueba y se corrigió). Pruebas simulando red caída, respuesta perdida, desconexión a mitad de cola, dos dispositivos en conflicto, borrados y operaciones inválidas: `tests/test_sincronizacion.py`. **No está conectado todavía** a `ColaTrabajos`/agenda ni expuesto por HTTP en el portal (falta un adaptador y la ruta en `remoto/servidor.py`). Revertir: borrar módulo y prueba.

## D23 — Vista de agenda en el tablero

`core/agenda_vista.py`: `listar` (vencidos y pendientes primero, luego los últimos completados; estado pendiente/vencido/avisado/hecho, vencimiento en palabras, entrega visual/voz y `version` = huella de la fila) y `editar` (texto, fecha o hecho; rechaza con 409 si la fila cambió mientras se editaba, por voz u otra pestaña; cambiar la fecha rehabilita el aviso; marcar hecho no avisa; el cambio queda en el historial como «editado en el tablero»). El tablero suma `agenda` a `/datos`, `POST /agenda` (mismas protecciones de origen) y una sección «Agenda» con texto, fecha, Guardar y Hecho/Reabrir. Se usa el mismo almacén SQLite que el Vigilante y las tools de voz. Pruebas (`tests/test_agenda_vista.py`): edición y recarga, conflicto, validaciones y, con el Vigilante real y reloj simulado, las siete situaciones de D4: trabajando y música (pantalla y voz a la hora), vídeo, conversando y silencio (pantalla a la hora, voz al liberarse, sin repetir), ausente (voz al volver) y suspendido (vencido visible y todo al reanudar), más «avisar nunca completa». **Con H06 real (vídeo detectado de verdad) y en navegador real queda sin verificar**; la prueba usa un `disponible` simulado. Revertir: quitar el módulo, el POST y la sección.

## J09 — Guardar credenciales en el llavero del sistema

La clave entra por la entrada estándar al guardar y sale por la salida estándar al leer (nunca en argv). `LlaveroCerrado` (secret-tool ausente, sin D-Bus, bloqueado o sin respuesta) y `ClaveAusente` son errores distintos y sus mensajes jamás copian el valor (se probó con un `secret-tool` simulado que devuelve la clave dentro de su propio error). `ocultar` tapa claves conocidas y patrones típicos antes de registrar; `sin_claves_en_config` detecta credenciales en `DEFAULT_CONFIG`, `config.json` y `config.local.json` (acepta referencias `llavero:servicio` resueltas con `resolver`). No se escribió ninguna clave en el llavero real. Pruebas: `tests/test_llavero.py`. **Sin cliente que lo use todavía** (J08 DeepSeek solo si lo pides). Revertir: borrar módulo y prueba.

## E09 — LFM3-1.7B Q4_K_M

**Verificación E2 antes de descargar:** repositorio oficial `LiquidAI/LFM3-1.7B-GGUF` (16 idiomas, llama.cpp), licencia LFM Open License 1.0 (uso personal), archivo `LFM3-1.7B-Q4_K_M.gguf` de 1 099 627 808 bytes, SHA-256 publicado `3793e1e6…c93c4` **coincide** con el descargado; había 27 GB libres. Queda en `models/llm/` (no versionado). **Prueba** con `benchmarks/benchmark_charla.py` (mismo prompt real y 12 frases, CPU, `--salida benchmarks/results/e09` para no pisar la medición anterior): LFM3 arranca en 1,0 s, primer token mediano 0,32 s (peor 0,44; Bonsai 0,46, Tiny Aya 0,60), 24,8 tok/s (Bonsai 35,9, Tiny Aya 11,9), RAM 0,24 GB y ninguna respuesta cortada por límite. Termina en pregunta 9/12 (Bonsai 7/12, Tiny Aya 7/12). **Calidad:** a simple vista fluida pero con inventos («pulpos con tres corazones… gargantas», «salsa roja/verde» de Grupo Niche) y repite el «café con pan»; no se puede dar veredicto sin la calificación a ciegas (`benchmarks/results/e09/charla_ciega.md`, clave en `charla_clave.json`), que **te toca a ti**. Resultados: `benchmarks/results/e09/charla.md`. Revertir: borrar el GGUF y la carpeta `e09`.

## E11 — LFM3-1.7B QAD Q4_0

**Verificación E2:** mismo repositorio oficial `LiquidAI/LFM3-1.7B-GGUF` (licencia LFM Open License 1.0), archivo `LFM3-1.7B-QAD-Q4_0.gguf` de 1 049 615 680 bytes con SHA-256 `43a7d09a…2452` **coincidente** con el publicado. **Comparación** con el mismo banco de charla que E09 (CPU, 12 frases, carpeta `benchmarks/results/e11`): Q4_K_M arranca en 1,1 s, primer token 0,33 s (peor 0,58), 19,7 tok/s, 0,23 GB, 9/12 terminan en pregunta; QAD Q4_0 arranca en 1,0 s, primer token 0,46 s (peor 0,70), 18,1 tok/s, 0,24 GB, 7/12. Ninguna se corta por límite. Sobre ~1,05 GB contra ~1,10 GB, la QAD ahorra 5 % de disco pero no ahorra RAM ni tiempo; su única ventaja posible sería de calidad (la entrenaron con conciencia de cuantización) y eso solo lo dice la calificación a ciegas (`benchmarks/results/e11/charla_ciega.md`; **te toca a ti**). Nota: la tok/s de Q4_K_M varió 24,8 → 19,7 entre E09 y E11 por carga del equipo, así que las diferencias de velocidad menores de ~25 % no son concluyentes. Revertir: borrar el GGUF y la carpeta `e11`.

## E16 — Qwen3.5-2B Conversational

**Verificación E2:** la búsqueda de «Qwen3.5-2B Conversational» solo devolvió los GGUF genéricos de Qwen3.5-2B (unsloth, lmstudio-community, bartowski); no hay una variante «Conversational» distinta, así que **no se descargó nada** y se usó el `Qwen3.5-2B-Q4_K_M.gguf` que ya estaba en `models/llm/` (sin descarga). **Medición** con el banco de charla (CPU, 12 frases, `benchmarks/results/e16`) junto a Tiny Aya como referencia en la misma pasada: Qwen3.5-2B arranca en 2,3 s, primer token 0,44 s (peor 0,67), 16,1 tok/s, 0,31 GB, y **ninguna** respuesta termina en pregunta (Tiny Aya: 0,64 s, 9,4 tok/s, 0,67 GB, 5/12). Respuestas muy cortas, de una frase, fluidas pero con inventos («Grupo Niche tiene una receta…») y sin hacer preguntas de vuelta, lo que en una charla se nota seca. Veredicto de naturalidad: **te toca la calificación a ciegas** (`benchmarks/results/e16/charla_ciega.md`). Revertir: borrar la carpeta `e16`.

## E12 — Nemotron Bolt E2B

Criterio de la guía E2: «E12–E17 se ejecutarán únicamente cuando aporten una capacidad o mejora potencial que justifique el consumo». **Decisión: no se descargó ni se midió.** Su atractivo sería multimodal y la visión está retirada a propósito; J14/J15 resuelven leer la pantalla con accesibilidad y OCR local sin cargar un modelo visual, y J16 compara candidatos visuales solo si eso no basta. Para diálogo ya hay tres candidatos medidos (E09, E11, E16). Reabrir si J15 muestra pantallas que el OCR no resuelve, o si la calificación a ciegas deja a todos los candidatos de charla por debajo de Tiny Aya.

## E13 — Olala mini 7A1B

Criterio E2: solo si aporta una capacidad que justifique el consumo. **Decisión: no se descargó ni se midió.** La «planificación bajo demanda» que cubriría ya la hace `core/planes.py` (F08–F11, F14) de forma determinista y con pruebas, y los encargos largos los hace el trabajador Qwen3.5-4B. Un modelo de unos 7 000 M de parámetros competiría por memoria con el reconocimiento de voz, la voz y los demás modelos (E27 mide justo esa competencia, todavía pendiente) y no hay un caso real que hoy falle por falta de planificación. Reabrir si F08 deja órdenes que no sabe partir y el corpus lo demuestra.

## E14 — Salamandra 7B FC

Criterio E2. **Decisión: no se descargó ni se midió.** Sí existe (`BSC-LT/salamandra-7b-fc-2607-GGUF`, oficial, pensado para llamadas a herramientas en español), pero elegir herramienta tiene que costar menos de un segundo y hoy se hace con atajos de regex (determinista) más el router propio (`router-bmo-q8_0.gguf`) más la validación de F07; un modelo denso de ~7 000 M de parámetros en CPU no entra en ese presupuesto ni en la memoria compartida con los demás motores. Reabrir si E28 o el corpus de herramientas (E04/E05) muestran que el router se queda por debajo de lo exigido; entonces conviene medirlo como candidato con el mismo corpus (`benchmarks/evaluar_herramientas.py`).

## E15 — Aion 2.3B

Criterio E2 (licencia, formato, procedencia y hash). **Decisión: no se descargó ni se midió.** El índice solo muestra reempaquetados GGUF de terceros (`AtomicChat/Aion-1.0-Instruct-2.3B-GGUF`, `SandLogicTechnologies/…`, una variante «Uncensored»); el original es de Microsoft y no se encontró un GGUF oficial, así que no hay una procedencia que cumpla E2. Para resúmenes y memoria ya se usa Bonsai 2B / Qwen3.5-4B y la memoria automática (`core/memoria_auto.py`) guarda la frase tal cual; no hay un fallo de resúmenes demostrado por el modelo. Reabrir si aparece un GGUF oficial y `benchmarks/benchmark_memoria.py` muestra que mejora los resúmenes.

## E17 — ZONOS3-Mini

Criterio E2. **Decisión: no se descargó ni se midió.** La voz actual (Piper) ya suena (confirmado por el usuario) y la clonación de voz quedó descartada como camino en pruebas anteriores (`benchmarks/results/tts_clonacion.md`); además la calidad de un TTS se decide escuchando (I10/I13 están en la sesión de escucha de R18), no con una métrica que yo pueda dar. Reabrir cuando I13 (TTS alternativos) se haga con el usuario.

## E10 — Cohere Transcribe Nano

**Verificación E2:** `CohereLabs/cohere-transcribe-2.0-nano` (oficial, Apache-2.0, 450 M, 14 idiomas con español; SHA-256 del peso coincide con el publicado; 27 GB libres). **Formato:** safetensors para Transformers ≥ 5.27, sin código remoto; no hay versión sherpa-onnx ni ONNX de la 2.0 Nano. No está en el `venv` del proyecto (falta PyTorch, Python ≥ 3.11): se probó en un entorno temporal aparte, offline y con `python -I`, sin tocar el del proyecto. **Integración con frase conocida:** «abre whatsapp» → «Abre WhatsApp.»; luego las 200 tomas del corpus: WER de corpus 4,5 % (Nemotron 6,97 %, Parakeet 9,35 %), RAM pico 1,4 GB, 2,1–2,7 s por toma (sin streaming). **Conclusión para C12:** es un competidor serio en exactitud, pero no sustituye a Nemotron como motor principal por latencia; encaja en la segunda pasada selectiva de C14. Detalle y tabla por tipo: `benchmarks/results/e10_cohere_transcribe.md`; script: `benchmarks/exploratorio/cohere_transcribe_nano.py`. El modelo descargado (912 MB) y el entorno quedan en la carpeta temporal de sesión, no en el proyecto.

## C06 — Medir WER, nombres propios, números y negaciones

`benchmarks/linea_base_stt.py`: fija la normalización («norm-1», minúsculas sin tildes ni puntuación), el motor (Nemotron 560 ms español, sherpa-onnx 2.0.3, huellas del encoder/decoder/joiner) y mide WER = (sustituciones + omisiones + inserciones) / palabras de referencia sobre la partición de **validación** (150 tomas de la sesión nueva; el manifiesto la asignó a validación por la semilla, las 50 antiguas son entrenamiento). Resultado: 812 palabras, 35 sustituciones, 15 omisiones, 2 inserciones → **WER 6,40 %** (6,79 % medio por frase), latencia 0,285 s. Por categoría de palabra de referencia: **nombres propios** (términos de C05) 35/40 = 87,5 %, **números** 39/40 = 97,5 %, **negaciones** 7/8 = 87,5 %, resto 681/724 = 94,1 %. Reproducible: dos corridas dieron resultados idénticos. El informe guarda solo números (no las transcripciones, que son la voz del usuario): `benchmarks/results/stt_linea_base.json`. Limitación: las negaciones son solo 8 palabras y los nombres 40, así que las cifras por categoría tienen mucho margen de error; la partición de **evaluación** sigue vacía. Pruebas de la alineación y las categorías: `tests/test_linea_base_stt.py`. Revertir: borrar script, prueba e informe.

## E18 — Hilos de llama.cpp en CPU

`benchmarks/barrido_llama.py hilos`: LFM3-1.7B Q4_K_M, contexto 4096, CPU pura (-ngl 0), prompt real de charla, 3 medidas por punto (mediana, se descarta la primera), con el equipo libre y con 6 procesos quemando CPU (la contención de STT/TTS). Equipo libre: 2 hilos 0,83 s · 4 0,70 · 6 0,58 · 8 0,43 · 12 **0,38** · 16 0,39 s; tok/s 10→22. Con carga: 8 hilos **0,41 s**, 12 hilos 0,40 s, 16 hilos 0,81 s (se pisan con los procesos competidores). Conclusión: la mejor zona son **8–12 hilos**; usar los 16 lógicos solo ayuda sin competencia y se degrada en cuanto hay otro trabajo, así que el valor por defecto (`OLLAMA_NUM_THREAD`) debe mantenerse en ≤12. Con solo 3 medidas por punto el ruido es de ±15 %, tómese como orden de magnitud. Tablas: `benchmarks/results/e18_hilos.md/.json`. Revertir: borrar script y resultados.

## E19 — Afinidad entre núcleos de rendimiento y eficiencia

Topología real (`/sys/devices/cpu_core|cpu_atom`): rendimiento = CPU 0–7 (4 núcleos con HT), eficiencia = CPU 8–15 (8 núcleos). `barrido_llama.py afinidad` aplica `sched_setaffinity` solo al proceso del servidor (termina con él: no queda nada que restaurar). LFM3-1.7B Q4_K_M, 4 medidas por punto. **Equipo libre:** todos (16 hilos) 0,42 s / 22,9 tok/s; solo rendimiento (8) 0,65 s / 19,5; solo eficiencia (8) **0,41 s** / 22,1. **Con 4 procesos quemando CPU:** todos 0,65 s / 16,0; rendimiento 0,52 s / 21,4; eficiencia **0,42 s** / 21,3. Conclusión: no hace falta pelear por los núcleos de rendimiento; con 8 hilos en los de eficiencia el LLM rinde igual y deja los de rendimiento libres para STT/TTS/GUI, y es robusto a la contención. Sin cablear al agente (solo medición); si se adopta, sería `os.sched_setaffinity` tras arrancar llama-server. Resultados: `benchmarks/results/e19_afinidad.md/.json`; pruebas de la topología en `tests/test_barrido_llama.py`.

## E20 — llama.cpp Vulkan con descarga parcial y completa

Backend efectivo: `llama-server --list-devices` → `Vulkan0: Intel(R) Iris(R) Xe Graphics (ADL GT2)`, 17,8 GiB visibles (memoria compartida con la RAM). Esta build **no imprime** cuántas capas fueron a la GPU (y el log del agente filtra las líneas de carga), y la columna «backend» de `llama-bench` dice «Vulkan» incluso con -ngl 0; por eso la prueba de que la GPU trabaja es el cambio de rendimiento. LFM3-1.7B Q4_K_M, 8 hilos: **-ngl 0 (CPU):** prompt 292 t/s, generación 27,5 t/s, primer token 0,41 s. **-ngl 12 (parcial):** 303 / 17,6 t/s, 0,34 s. **-ngl 99 (todo):** **410** / 16,0 t/s, **0,27 s**, RAM del proceso 0,14 GB (los pesos viven en la memoria de la GPU, compartida). Conclusión: la iGPU acelera el prompt (+40 %) pero frena la generación (−40 %); para respuestas cortas de charla gana el primer token, para respuestas largas gana la CPU. Parcial es el peor de los dos mundos. Resultados: `benchmarks/results/e20_vulkan.md/.json` (`barrido_llama.py gpu`).

## E21 — llama.cpp SYCL para Iris Xe

Comprobado el 17 dic 2026: no existen `icpx` ni `sycl-ls`, y `llama.cpp/build/bin` solo trae el backend Vulkan (`libggml-vulkan.so`). Habría que instalar oneAPI Base Toolkit (varios GB, repositorio de Intel) y recompilar llama.cpp con `-DGGML_SYCL=ON`; eso modifica el sistema más allá de las descargas aprobadas (E09–E17), así que no se hizo. La alternativa medida para la iGPU es Vulkan (E20: `Vulkan0 Intel Iris Xe`, prompt +40 %, generación −40 %). Si algún día se quiere, el procedimiento sería: instalar oneAPI, compilar con SYCL, repetir `benchmarks/barrido_llama.py gpu` y descartar toda corrida donde `llama-bench` no muestre el dispositivo SYCL.

## E22 — OpenVINO GenAI en CPU e iGPU

Comprobado el 17 dic 2026: no hay paquete `openvino`/`openvino-genai` en el `venv` del proyecto ni en el sistema. Instalarlo (cientos de MB) y exportar un modelo a IR (`optimum-cli`, descarga de pesos y conversión) no entra en las descargas aprobadas (E09–E17). Queda como idea: exportar LFM3-1.7B o Qwen3.5-2B a OpenVINO INT4, medir CPU e iGPU con `openvino_genai.LLMPipeline` y comparar la fidelidad con las respuestas de llama.cpp sobre el corpus de charla.

## E24 — Caché KV y reutilización de prompts

`barrido_llama.py cache` (LFM3-1.7B Q4_K_M, 8 hilos, ctx 4096, `--cache-ram 1024`, un slot): con el prompt real de charla (~500 tokens) y cinco preguntas distintas, primer token mediano **0,23 s** cuando el prefijo ya está en caché frente a **1,82 s** cuando el prefijo cambia (aquí con una marca «[sesión i]» al inicio). **Aislamiento:** una sesión con un código secreto en su prompt de sistema, seguida de otra con prompt distinto que pregunta por «el código de la sesión anterior»: la respuesta no contiene el código (el servidor reutiliza solo el prefijo textual idéntico, no el contenido de otra sesión). Consecuencia práctica: el prompt de sistema y los ejemplos deben ir **primero y sin cambios**, y lo variable (memoria recuperada, hora) al final, como ya hace el agente. Resultados: `benchmarks/results/e24_cache.json`.

## E25 — Contextos de 2.048, 4.096 y 8.192 tokens

`barrido_llama.py ctx` (LFM3-1.7B Q4_K_M, 8 hilos, sin caché): para cada tamaño, tres entradas: el prompt real de charla (~500 tokens, primera petición en frío), una entrada que ocupa ≈75 % del contexto y otra ≈130 %. Primer token «normal» 1,7 s en los tres (es una petición en frío; con caché, E24, baja a 0,2 s). Entrada al 75 %: **5,0 s** (ctx 2048), **10,1 s** (4096), **24,3 s** (8192): el coste crece con los tokens que hay que leer, no con el límite. Entrada del 130 %: llama-server la **rechaza con HTTP 400**, no la trunca en silencio (el agente debe recortar antes). RAM pico del proceso 0,16 / 0,19 / 0,24 GB. Conclusión: 4096 basta para el prompt real (~500 tokens + historial); 8192 solo si se quiere memoria larga pegada, y entonces conviene la caché. Resultados: `benchmarks/results/e25_contextos.json`.

## E23 — Comparación Q4, Q5, Q6 e IQ compatibles

Las únicas cuantizaciones disponibles de una misma familia son LFM3-1.7B Q4_K_M y QAD Q4_0 (medidas en E11) y Qwen3.5 Q4_K_M. Q5, Q6 e IQ exigen descargar archivos nuevos (1–2 GB cada uno), fuera de las descargas aprobadas (E09–E17). Con el script `benchmarks/barrido_llama.py` basta añadir cada GGUF y comparar con el corpus de charla (`benchmarks/benchmark_charla.py`) cuando se apruebe.

## E26 — Decodificación especulativa cuando sea compatible

Compatibilidad: el borrador debe compartir vocabulario con el modelo grande; Qwen3.5-2B y Qwen3.5-4B (ya instalados) lo hacen; LFM3, Bonsai y Tiny Aya no tienen un hermano menor. La opción `-md` por sí sola carga el borrador pero **no activa** la especulación: hace falta `--spec-type draft-simple` (sin eso los contadores salían en 0 y la velocidad no cambiaba, una trampa de esta build). Medido en CPU, 8 hilos, ctx 4096, temperatura 0, 4 preguntas de charla de 100 tokens, borrador de hasta 6 tokens: **base 7,5 tok/s, 0,68 GB; con borrador 4,2 tok/s, 1,06 GB**; de 494 tokens propuestos se aceptaron 198 (**tasa 40 %**). El borrador de 2B cuesta casi tanto como el modelo de 4B y falla demasiado, así que la velocidad neta **baja 44 %** y la RAM sube 0,38 GB. Conclusión: no usarla en esta CPU; solo tendría sentido con un borrador mucho más pequeño (≤0,5B) del mismo vocabulario. Script: `benchmarks/exploratorio/especulativa.py`; resultado: `benchmarks/results/e26_especulativa.json`.

## E27 — Competencia entre STT, TTS, conversación y trabajador

Cada función en bucle 60 s, sola y las cuatro a la vez (`benchmarks/competencia_recursos.py`). p50 sola→junto: STT 0,62→1,29 s, TTS 0,53→2,57 s, charla 1,8→10,7 s, trabajador 9,5→74,7 s. p95 junto: 5,4 / 5,9 / 26,0 / 74,7 s. Pérdidas (peticiones que no terminaron en la ventana): STT 6 de 31, TTS 18 de 20, charla 5 de 5, trabajador 1 de 1. Pico de RAM conjunta 2,23 GB. Conclusión: el trabajador no debe correr durante un turno de voz; la CPU es el cuello, no la RAM. Resultados: `benchmarks/results/e27_competencia.md` y `.json`.

## E28 — Selección automática de configuración por función

`benchmarks/seleccion_configuracion.py` + `tests/test_seleccion_configuracion.py` (8 pruebas). `seleccionar` aplica `informe_comparativo.clasificar` y toma el primer puesto por función; sin candidato válido conserva el del perfil previo. Con `--competencia e27_competencia.json` ("con Orión activo") la latencia se multiplica por p50 junto/solo y la estabilidad por la fracción de peticiones terminadas: con lo medido en E27 el trabajador (1 de 2 terminadas) queda descartado y se conserva el previo. `aplicar` escribe el perfil de forma atómica, llama a `verificar` y, si devuelve falso o lanza, restaura el archivo previo (o lo borra si no existía). Límite: no se ejecutó sobre candidatos reales porque calidad y exactitud dependen de las calificaciones a ciegas pendientes (e09/e11/e16); no se cableó al agente. Reversión: borrar los dos archivos.

## G09 — Batería

`MonitorBateria` en `core/monitores.py` (lee solo `/sys/class/power_supply/BAT*`) y registrado en `centro_avisos.crear` tras la red. Aviso al bajar de 20 % descargando, «crítico» bajo 10 %, cada uno una vez; «recuperado» al conectar el cargador o subir 5 puntos sobre el umbral (rearma). Equipo sin batería, lectura inválida o ausente: sin incidentes. Solo propone conectar el cargador. Pruebas: descarga, conexión, oscilación en el borde, sin batería, lectura real (6 en `tests/test_monitores.py`; `test_centro_avisos` ajustado a la nueva lista). Esta máquina tiene BAT0 (descargando, 24 %), así que la lectura real se ejerció. Sigue detrás de `monitores_activos` (apagado por defecto). Revertir: quitar la clase, su línea en `crear` y las pruebas.

## H09 — Validar encendido y disponibilidad del televisor

`estado_tv(timeout=2)` en `tools/mis_tools/control_tv.py`: consulta `:8001/api/v2/`; PowerState «on» → encendida; en espera o sin atender pero con la IP confirmada por ARP (`ip neigh` REACHABLE, sin tráfico propio) → apagada; nadie contesta → sin_respuesta. Nunca lanza. `_encendida()` la usa, y abrir app, apagar y los tres volúmenes dicen «apagada» o «no responde en la red» según el caso. **Medido en la Samsung AU8000 real (17 dic 2026):** apagada → «apagada» en 2,0 s; encendida → «encendida» en 0,00–0,02 s (3 lecturas). **No verificado en físico:** «sin_respuesta» (haría falta desenchufar la TV o sacarla del wifi); solo con pruebas simuladas. 7 pruebas nuevas en `tests/test_control_tv.py`; el fixture de volumen ahora simula la TV encendida. Revertir: quitar `estado_tv`, `_vecino_alcanzable`, `_aviso_no_encendida` y las 3 comprobaciones de volumen.

## H13 — Mejorar control local de YouTube y aplicaciones del televisor

`tv_control` y `tv_app_activa` en `tools/mis_tools/control_tv.py`. Solo teclas de reproducción y navegación (`KEY_PAUSE/PLAY/FF/REWIND/RETURN/HOME`); encender, apagar y volumen siguen en sus tools; permisos: `tv_control` reversible, `tv_app_activa` lectura. Atajos anclados («pausa el video en la tele», «ve al inicio de la tele»); «pausa en spotify» sigue yendo a Spotify. Antes de mandar la tecla se consulta H09 (apagada y sin respuesta se dicen distinto) y, si la conexión se cae al enviar, responde «dejó de responder; no sé si se ejecutó». Pausa/reanudar/adelantar dicen «Mandé…; la tele no me dice si lo aplicó»; atrás e inicio releen la app y solo dicen «salí de X» si X estaba en pantalla y ya no. `youtube_tv` ahora espera a que YouTube figure abierto antes de decir que está abierto. **Probado en la Samsung AU8000 (17 dic 2026), con el usuario mirando la pantalla:** inicio abrió el menú de apps; PAUSE, PLAY y ENTER pausaron/reanudaron YouTube (el usuario confirmó «todo funcionó»). Un primer intento de pausa/reanudar no hizo nada porque YouTube estaba en su pantalla de perfiles. **Límite medido:** la API REST de esta TV da `visible: false` para YouTube incluso a pantalla completa o en la selección de perfil (solo `running: true`), así que la app «en pantalla» no se puede confirmar para YouTube; `tv_app_activa` lo dice («está corriendo… no puedo confirmar cuál está en pantalla») en vez de inventarlo, y `tv_abrir_app` también. **No verificado en físico:** la desconexión a mitad de un control (solo simulada; sí se verificó la TV desenchufada en H09). Pendiente sugerido por el usuario: elegir el perfil de YouTube automáticamente (KEY_ENTER sobre el perfil resaltado) al abrir la app. Corpus de herramientas: TE-073 y TE-074; contadores a 74 casos, 62 herramientas, 98 totales. Revertir: quitar `app_activa`, `_app_corriendo`, las dos tools, los casos del corpus, los permisos y la espera en `youtube_tv`.

## H13 (ampliación) — Elegir el perfil de YouTube al abrirlo

`youtube_perfil_espera_s` (config; 0 = apagado, valor por defecto): tras lanzar YouTube desde cero, `_elegir_perfil_youtube` espera ese tiempo y pulsa `KEY_ENTER` sobre el perfil resaltado. No pulsa si YouTube ya corría (retoma y ENTER lo pausaría) ni si no se pudo saber. Lo usan `tv_abrir_app` y `youtube_tv`. Pruebas en `tests/test_control_tv.py` (espera, no pulsar, fallo de la TV, solo YouTube, lectura de config). **Prueba física (17 dic 2026, Samsung AU8000), con 5 s: no conviene activarlo.** Con YouTube cerrado de verdad, el ENTER a los 5 s dejó entrar al perfil y además **reprodujo un video** (el usuario vio como si fueran dos ENTER). Repetido sin ninguna tecla, YouTube **entró solo al perfil** en menos de 20 s. Es decir, en esta TV la pantalla de perfiles se salta sola y el ENTER cae sobre la pantalla principal. La función queda implementada pero apagada en `config.local.json`; si vuelve a quedarse en la pantalla de perfiles, se activa con `"youtube_perfil_espera_s": N` y habría que medir cuánto tarda el salto automático. Revertir: quitar `_espera_perfil_s`, `_elegir_perfil_youtube`, sus dos llamadas y la clave de config.

## H10 — Comprobar disponibilidad de la aplicación oficial de Spotify en Tizen

Consulta de solo lectura a la API REST local de la TV (17 dic 2026), sin credenciales ni identificadores de red. Dispositivo: **UN60AU8000KXZL** (`21_NIKEL_UHD_BASIC`, «Samsung AU8000 60 TV»), SO Tizen, país **CO**, idioma es_MX; el firmware figura «Unknown» en la API. `GET :8001/api/v2/applications/3201606009684` → 200: «Spotify - Music and Podcasts», **versión 2.1.71**, `running: false` (instalada, no abierta). El ID vecino `3201606009710` da 404, así que la respuesta distingue instalada de no instalada. DIAL (:8080) responde 404 a «Spotify»: la app no se registra por DIAL, así que no se puede lanzar ni leer su estado por esa vía (sí por `run_app` del WebSocket, no probado aquí). Bloqueo: ninguno para la disponibilidad. Lo que sigue sin comprobar es que el televisor aparezca como destino de Spotify Connect (H08) y la transferencia (H12). Reproducir: `curl http://<tv_ip>:8001/api/v2/applications/3201606009684`.

## H08 — Comprobar Spotify Connect en la Samsung AU8000

Prueba del 17 dic 2026 con la Samsung UN60AU8000KXZL y el cliente oficial de Spotify (sin credenciales ni cuentas registradas aquí). **Estado inicial:** con la app cerrada en la TV, el usuario la ve fuera de la lista de dispositivos (la había usado antes con Spotify Connect). Aun así la TV anunciaba en la red local el servicio `_spotify-connect._tcp` (`avahi-browse`, IPv4, host Samsung.local, puerto 42328): el anuncio local no basta, hace falta la app abierta. **Lanzar la app por red:** `POST :8001/api/v2/applications/3201606009684` → 200; Spotify pasó a `running: true, visible: true` en menos de 3 s. (Esta TV sí acepta el lanzamiento por REST aunque DIAL y `ed.apps.launch` no lo hagan; es la vía para una futura herramienta de abrir Spotify en la tele.) **Resultado:** con la app abierta, el usuario confirma que el televisor aparece en la lista de dispositivos del cliente oficial (eligió «Samsung AU8000 60 TV»). Dispositivo: modelo UN60AU8000KXZL, app Spotify 2.1.71 (H10). No se transfirió reproducción: eso es H12. Sin cambios de código.

## H12 — Verificar reproducción en TV y retorno al computador desde Spotify Connect

Prueba física del 17 dic 2026 (09:42–09:43), Samsung UN60AU8000KXZL con Spotify 2.1.71 abierto (H08, H10) y el cliente oficial de Spotify del computador; sin API, sin credenciales ni tokens. Protocolo: el usuario ejecuta cada transferencia y dice qué oye; yo registro el audio real del PC con `pactl list sink-inputs` (flujos de Spotify) y el estado MPRIS. **1) En el PC:** suena (MPRIS Playing; 3 flujos de Spotify en PipeWire). **2) Transferido a «Samsung AU8000 60 TV»:** el usuario oye la canción por la TV y el PC en silencio; el PC pasó a **0 flujos de audio**, es decir, el computador dejó de emitir. **3) Transferido de vuelta al PC:** el usuario oye el PC y la TV en silencio; el PC volvió a **3 flujos**. La app de la TV siguió abierta y visible en los tres pasos. Observación: MPRIS del PC sigue en «Playing» mientras suena en la TV (el cliente refleja la sesión remota), así que **no sirve** para saber dónde suena; el indicador fiable es el número de flujos de audio del PC. Por qué no se usó la API de Spotify: el procedimiento pide el cliente oficial, la API exige cuenta Premium y token, y su política se evalúa en H11. Sin cambios de código.

## H11 — Evaluar panel manual independiente para Spotify

Revisión del 17 dic 2026 en fuentes oficiales de Spotify for Developers. **Fuentes:** blog «Update on Developer Access and Platform Security» (6 feb 2026), blog «Updates to Spotify for Developers» (8 dic 2026), Developer Policy y Developer Terms (efectivas para desarrolladores existentes desde el **7 ene 2027**), documentación de Spotify Soloist. **Alcance vigente:** el antiguo Development Mode es ahora el nivel **Personal** («proyectos de afición, aprendizaje y uso personal»): cuenta **Premium** obligatoria, **un** Client ID por desarrollador, hasta **5** usuarios autorizados y solo los endpoints soportados (cambios de feb 2026). Para uso comercial hay nivel Business (verificación KYB). **Prohibido (Policy III.13 y III.14):** rastrear o automatizar el acceso para recoger contenido de Spotify, **usar contenido o datos de Spotify para entrenar o alimentar modelos de ML/IA**, y analizar el contenido para perfiles o métricas. **También:** el streaming por la plataforma solo para Premium (IV.1); Spotify puede revocar o degradar el acceso (VII.3.6); el usuario debe poder desconectar su cuenta y sus datos se borran en 5 días (I.2). **Conclusión:** un panel manual que el usuario pulsa a mano, con su propio Client ID, es un uso personal permitido. Lo que **no** debe hacerse es que el contenido de Spotify (nombres de canciones, listas) llegue al LLM, al router o a las herramientas de voz: por eso el panel va aislado, sin módulos compartidos con la voz. Con voz basta el cliente oficial y Spotify Connect (H08, H12) y el control MPRIS local que ya existe. **Alternativa oficial:** Spotify Soloist (cliente headless oficial, API key propia, builds que caducan a los 90 días); no se adopta ahora. **Límites de esta revisión:** no leí el texto completo de los Términos ni de la Policy (solo los puntos citados, resumidos por un asistente); revisar de nuevo antes del 7 ene 2027 y cuando cambie la política. Sin cambios de código. La implementación pasa a **H14**, con la credencial fuera del alcance del agente (decisión del usuario: su cuenta es Premium y bloqueará explícitamente el acceso del agente a su API).

**Corrección del mismo día tras leer la cláusula completa (Developer Policy, sección III, efectiva el 7 ene 2027).** El resumen anterior omitió la cláusula que más pesa: **III.03 «No crear un agente o asistente (incluido cualquier agente o asistente de IA) ni ningún SDA que permita a un usuario controlar Spotify con su voz, ojos, háptica u otro gesto»**. Por tanto **Orión (asistente de voz) no puede usar la Web API de Spotify**, ni como herramienta del modelo: la prohibición es sobre el tipo de aplicación, no sobre entrenar modelos. III.14 (usar Spotify Content «para entrenar o ingerir en un modelo de ML/IA») es más discutible para una herramienta que solo ejecuta una orden, pero un resultado de la API que llegue al LLM podría contar como «ingerir»; no hace falta resolverlo porque III.03 ya decide. También: III.05 (no integrar con contenido de otro servicio) y III.11 (no replicar la experiencia central de Spotify; debe aportar valor propio). **Lo que sigue permitido:** el cliente oficial y Spotify Connect (H08, H12), el control MPRIS local del cliente de escritorio (no usa la Web API) y un **panel manual de uso estrictamente personal** que el usuario maneja a mano y que no recibe órdenes de voz. Conclusión actualizada: panel manual = viable (H14); voz con la Web API = **no**. Pendiente de leer: el texto completo de los Developer Terms.

## E09 · E11 · E16 · E28 — Calificación a ciegas y estado «en progreso»

La usuaria calificó las tres hojas (12 frases cada una) el 17 dic 2026. Medias: Tiny Aya 2,33 (24 notas), LFM3-1.7B Q4_K_M 1,88 (24), Bonsai 1,75 (12), LFM3 QAD Q4_0 2,33 (12), Qwen3.5-2B 2,33 (12). Su veredicto: los modelos decepcionan, casi todas las respuestas le disgustaron. Detalle completo con el modelo revelado y las notas por frase en `docs/orion/CALIFICACION-CHARLA.md`. Decisión: E09, E11, E16 y E28 pasan a **en progreso**; no se cambia el modelo de charla actual (Tiny Aya) y un modelo mayor revisará las notas y el prompt. Las tres hojas con las notas quedan versionadas junto a sus claves.

## Referencia con modelos de 4B (17 dic 2026)

`benchmark_charla.py` con el mismo banco (12 frases, CPU, prompt real) sobre Qwen3.5-4B Q4_K_M, Ternary-Bonsai-2-4B Q2_0 y Tiny Aya como ancla, para tener una referencia mayor antes de que un modelo grande revise las notas de `CALIFICACION-CHARLA.md`. Velocidad: Qwen3.5-4B primer token 1,09 s (peor 3,14), 6,3 tok/s, 0,55 GB, 2/12 terminan en pregunta, ninguna cortada por límite; Bonsai-4B 1,28 s, 9,9 tok/s, 0,55 GB, 7/12; Tiny Aya 0,56 s, 11,9 tok/s, 0,68 GB, 8/12. Es decir, el 4B tarda el doble en el primer token y va a casi la mitad de velocidad que Tiny Aya. Resultados en `benchmarks/results/ref4b/` (hoja a ciegas `charla_ciega.md`, clave en `charla_clave.json`); **la usuaria calificó la hoja**: Qwen3.5-4B 2,75; Bonsai-4B 2,08; Tiny Aya 2,00. Detalle y lectura en `CALIFICACION-CHARLA.md`.

## C07 — Tokenización compatible con Nemotron

17 dic 2026. **Corrige el sondeo anterior**, que decía que el modo beam devolvía texto vacío: lo hacía por no fijar el idioma; con `set_option("language", "es")` `modified_beam_search` decodifica. `audio/vocab_nemotron.py` parte cada término en piezas de `tokens.txt` (mínimo de piezas, `▁` al inicio, prueba el texto tal cual y en minúsculas, rechaza términos con caracteres sin pieza) y escribe el archivo de palabras clave de sherpa. El export no trae el modelo BPE, así que las palabras van ya partidas y con `modeling_unit="cjkchar"` (con `bpe` sherpa las omite). Los 16 términos de C05 se tokenizan (acentos de «Orión» incluidos, términos de dos palabras con sus espacios). Comprobación real: con la palabra clave «abre» y puntaje 3, «Habrá Spotify» pasa a «abre Spotify» sobre una toma del corpus. Atención para C08/C09: la búsqueda beam sin palabras clave ya cambió ese ejemplo («Abre» → «Habrá»), así que C08 debe medir si beam empeora el WER, y la mayúscula de las piezas (`▁S p ot…` frente a `▁sp ot…`) puede afectar el sesgo. Pruebas: `tests/test_vocab_nemotron.py` (7). Revertir: borrar `audio/vocab_nemotron.py` y su prueba.

## C08 — Búsqueda voraz contra beam de 2 y 4 caminos

17 dic 2026. `benchmarks/comparar_busqueda_stt.py`: mismo audio, 4 hilos, norm-1, un calentamiento por reconocedor, partición de validación (150 tomas, 812 palabras). **Voraz** WER 6,40 % (35 sustituciones, 15 omisiones, 2 inserciones; idéntico a la línea base de C06); **beam de 2** 6,53 % (35/17/1); **beam de 4** 7,76 % (35/27/1; sobre todo más omisiones). Acierto de nombres propios: 87,5 % / 90,0 % / 82,5 % (de 40 palabras: una palabra de diferencia, es ruido). Latencia medida en las primeras 40 tomas con la máquina sin otra carga (decodificar la toma entera): voraz 0,71 s, beam2 1,05 s, beam4 1,13 s. La corrida de 150 tomas coincidió con otras tareas y su latencia no sirve (se guarda marcada). Conclusión: beam no aporta precisión por sí solo y cuesta ~0,35–0,4 s más, así que el agente sigue en voraz; beam solo hace falta cuando se use una lista de palabras clave (C09). Informe: `benchmarks/results/stt_busqueda.json` (solo números). Pruebas: `tests/test_comparar_busqueda_stt.py`. Revertir: borrar script, prueba e informe.

## 17 de diciembre de 2026 · Inicio de la estabilización

Auditoría estática sobre `c1e676f`. Se reorganizaron la guía y las fichas. No se han ejecutado correcciones técnicas ni pruebas físicas en este paso documental. El registro R determina la siguiente unidad. Al empezar R01, toma la línea base de la suite y comprueba el orden de importación y aislamiento con un caso sintético. Los resultados históricos de A09 incluyen una reversión y los de C08 corrigen el sondeo previo sobre beam.


## R01 — Aislamiento seguro de herramientas

Fecha: 2026-12-17. Estado: verificada (pruebas); **no integrada**: ningún flujo del agente llama aún a `aislamiento.probar` ni a `revision_codigo` (solo sus pruebas).

**Hallazgo verificado:** `_aislado_hijo.py` importaba el módulo ANTES de aplicar los bloqueos, los bloqueos eran parches de Python (evitables con `ctypes`) y no había restricción de lectura (se veían `$HOME`, `config.local.json`, tokens). Línea base antes de tocar: 1306 pruebas pasan.

**Cambios:** `core/aislamiento.py` (bubblewrap: `--unshare-all --die-with-parent --new-session --clearenv`, `/usr` y las carpetas de código `core tools llm audio gui remoto ui cara venv` en solo lectura, `/tmp` y `/work` tmpfs de 64 MB, herramienta copiada a un directorio de preparación que se borra; límites de CPU/FSIZE/memoria, tiempo de pared, salida a archivo aparte con tope; sin bwrap → `abortado="sin_aislamiento"`, no se ejecuta nada), `core/_aislado_hijo.py` (descarta stdout/stderr de la herramienta, escribe el resultado en archivo; los parches de Python quedan como segunda capa), `core/revision_codigo.py` (J21: `proponer` exige `informe.aislado` y que `informe.huella` == huella del código; `incorporar` lo vuelve a comprobar).

**Pruebas:** `tests/test_aislamiento.py` (+8: import malicioso sin secretos ni escritura, `connect` crudo por ctypes falla, sin bwrap no se ejecuta, salida excesiva, valor enorme recortado, huella, limpieza tras tiempo agotado, uso legítimo importando el proyecto) y `tests/test_revision_codigo.py` (+3). Suite completa: 1317 pasan.

**Limitaciones:** la herramienta puede escribir su propio archivo de resultado (puede falsear su veredicto; no afecta al host, y J21 exige además aprobación humana de la huella). `RLIMIT_AS` ya no está en el padre, sigue dentro del hijo. Sin integración con J19 (propuestas) todavía.

**Reversión:** `git checkout core/aislamiento.py core/_aislado_hijo.py core/revision_codigo.py tests/test_aislamiento.py tests/test_revision_codigo.py`.

**Siguiente elegible:** R02 (G07/G16).


## R02 — Encargos condicionados y descargas

Fecha: 2026-12-17. Estado: integrada y verificada con archivos `.part` temporales; **no validada** con una descarga real de navegador.

**Hallazgos verificados:** (1) `agregar_condicionado` insertaba `pendiente` y luego actualizaba (ventana de carrera: un hilo trabajador podía tomarlo). (2) Nada en producción llamaba a `ColaTrabajos.notificar`: `MonitorDescargas.eventos` solo se usaba en pruebas. (3) El evento era genérico (`descarga_termino`), así que una descarga liberaba todos los encargos, y `encargar` prometía «te aviso» aunque el monitor estuviera apagado (`monitores_activos` es false por defecto). (4) Una cancelación dejaba el encargo esperando para siempre.

**Cambios:** `core/trabajos.py` (`_insertar` atómico, `agregar_condicionado`, `cancelar_esperando`, `cancelar` ahora acepta `esperando`), `core/descargas.py` (ID de descarga ruta+inodo, `en_curso`, `resolver`, `evento_de`, `publicar_en_cola`), `core/centro_avisos.py` (`suscriptores`, `crear(trabajos=)`), `agent.py` (pasa `self.trabajos` al centro), `tools/encargar.py` (`_esperar_descarga`, sin promesas falsas, clave `encargo-descarga:<id>`).

**Pruebas:** nuevo `tests/test_descargas_integradas.py` (11: dos descargas simultáneas con solo la correcta liberada una vez vía `CentroAvisos.revisar`, cancelación, estancamiento, varias sin nombre, ninguna, petición repetida, reinicio, cableado de `crear` y de `agent.py`, inserción atómica con 2 hilos, reinicio de la cola). `test_g16_frase_cuando_termine…` se reescribió porque codificaba el comportamiento erróneo (prometer sin monitor). Suite: 1328 pasan (un fallo de latencia de `test_turn` por CPU ocupada; pasa al repetir).

**Limitaciones:** el monitor mira cada `monitores_intervalo_s` (15 s); si el agente estaba apagado cuando terminó la descarga, el encargo queda esperando (no hay reconciliación al arrancar). Para usarlo hay que poner `"monitores_activos": true` (decisión tuya: el monitor puede hablar solo). Falta probar con una descarga real de Firefox/Chrome.

**Reversión:** `git checkout core/trabajos.py core/descargas.py core/centro_avisos.py agent.py tools/encargar.py tests/test_descargas.py` y borrar `tests/test_descargas_integradas.py`.

**Siguiente elegible:** R03.


## R03 — Consulta y cancelación de trabajos

Fecha: 2026-12-17. Estado: integrada (tools de voz + tablero) y verificada con pruebas; sin prueba hablada real.

**Hallazgos verificados:** `ColaTrabajos.cancelar` existía pero ningún tool ni el tablero lo exponía; `estado_trabajos` lanzaba `KeyError` con los estados `esperando`, `cancelado` o `revisar`; solo veía el último encargo; no se distinguía detener de descartar.

**Cambios:** `core/trabajos.py` (`cancelar_detallado` en transacción `BEGIN IMMEDIATE`: detenido / descartado / terminado / ya_cancelado / no_existe; `descartar_resultado`; `activos`; `resolver`), `tools/encargar.py` (`cancelar_encargo`, `descartar_encargo`, `estado_trabajos` completo con IDs), `core/permisos.py` (ambos en REVERSIBLES: voz verificada o confirmación en pantalla; desde REMOTO/COLA nunca por voz), `ui/tablero.py` y `ui/tablero.js` (`POST /trabajo`, mismos requisitos de Origin/JSON que el resto), corpus de herramientas (+2 casos, TE-075/076).

**Semántica:** un trabajo que ya corre no se puede abortar a la mitad (corre dentro de `paso`); se dice con franqueza y su resultado se descarta sin anunciarlo. «El último» es el último encargo pedido, esté en el estado que esté (nunca cancela uno más viejo por error). Sin número y con varios activos, pregunta.

**Pruebas:** `tests/test_cancelacion_trabajos.py` (15: frases, pendiente/espera, doble cancelación, cancelar durante la ejecución, cancelar tras terminar, carrera cancelar-vs-finalizar ×25, evento tardío, reinicio, resolución sin adivinar, estado, permisos, HTTP). Se actualizaron conteos fijos de `test_corpus_herramientas` (74→76 casos, 62→64 tools, 68→70 llamadas) y `test_evaluar_herramientas` (98→100) por las dos herramientas nuevas; no se debilitó ninguna aserción. Suite: 1342 pasan.

**Limitaciones:** falta decirlo por voz de verdad (el router de Bonsai puede no elegir estos tools; los atajos regex sí). `benchmarks/results/herramientas_esquemas.json` no se regeneró.

**Reversión:** `git checkout core/trabajos.py core/permisos.py tools/encargar.py ui/tablero.py ui/tablero.js benchmarks/corpus/herramientas_ejecucion.json tests/test_corpus_herramientas.py tests/test_evaluar_herramientas.py`; borrar `tests/test_cancelacion_trabajos.py`.

**Siguiente elegible:** R04.


## R04 — Entrega con recibo

Fecha: 2026-12-17. Estado: integrada y verificada con pruebas (incluida `ColaTTS` real con streams simulados); sin prueba con altavoz real.

**Hallazgos verificados:** (1) `ColaTrabajos.entregar` marcaba `entregado=1` ANTES de decirlo, sin recibo de voz: si el aviso fallaba o se cortaba, el resultado se perdía. (2) `paso()` guardaba el resultado y ponía `entregado=0` en dos transacciones (una caída entre ambas dejaba un «hecho» silencioso). (3) Un encargo con resultado vacío quedaba «hecho» y se anunciaba «Ya terminé…». (4) `CentroAvisos` marcaba el incidente como anunciado antes de que sonara. (5) `ColaTTS` entregaba recibo `True` también al cortar la usuaria el audio a mitad (no distinguía «completo»).

**Cambios:** `core/trabajos.py` (estados de entrega 0 pendiente · 2 enviando · 1 entregado · 3 incierta · 4 agotada; columnas `entrega_intentos/entrega_desde/entrega_inicio`; `entregar` en transacción inmediata con recibo ligado al intento; `recuperar` deja lo «enviando» incierto; `entrega_pendiente`), `core/avisos_entrega.py` (`recibo` traduce «cortado» para receptores antiguos salvo `distingue_cortes`), `audio/cola_tts.py` (manda «cortado» al interrumpir), `core/centro_avisos.py` (`con_recibo`, envío en vuelo, reintentos, agotados, vencimiento del envío, recuperación mientras suena). D12 de recordatorios no cambia (sigue tratando un corte como oído).

**Pruebas:** `tests/test_entrega_recibos.py` (17): recibo, guardado conjunto, fallo/corte con espera, reintentos limitados, recibo tardío, caída en «enviando», reinicio en cada transición, vencimiento, grupo y vídeo, resultado vacío, `avisar` que lanza, `ColaTTS` real, centro (activo solo al sonar, agotado, tardío, recuperación en vuelo, `crear`). Suite: 1359 pasan.

**Limitaciones:** `avisar` debe llevar el `Aviso` hasta la cola de voz (lo hace `BotGUI._decir_aviso`); un `avisar` sin recibo dejaría el trabajo «enviando» y tras `enviando_max_s` (600 s) se repetiría como incierto. Los incidentes del centro viven en memoria (tras un reinicio los monitores los vuelven a detectar). El tablero aún no muestra el estado de entrega. La ruta remota (celular) no emite recibo.

**Reversión:** `git checkout core/trabajos.py core/avisos_entrega.py audio/cola_tts.py core/centro_avisos.py`; borrar `tests/test_entrega_recibos.py` (las columnas nuevas de SQLite son inocuas).

**Siguiente elegible:** R05.


## R05 — Evento de regreso y recibos de recordatorios

Fecha: 2026-12-17. Estado: integrada y verificada con pruebas (Vigilante real con presencia/voz simuladas); sin prueba con ausencia, vídeo ni altavoz reales.

**Hallazgos verificados:** (1) `Vigilante.revisar` calculaba `volvio` como un borde de un solo ciclo y salía antes si la voz no estaba disponible: un regreso durante un vídeo o el modo silencio se perdía, y nada de eso estaba en disco. (2) La app abierta usaba un `set` en memoria (se perdía al reiniciar). (3) `_estado["ultimos"]` («eso» de «ya lo hice»/«pospón»/«pásalo») se fijaba al ENVIAR el aviso, no al sonar. (4) Un recibo de voz viejo podía marcar `avisado` sobre un recordatorio editado, porque `_anotar` solo comparaba `cuando` (los de regreso/app tienen `cuando=None`).

**Cambios:** `tools/recordatorios.py` (`_marcar_evento` guarda `entregas["regreso"|"app"]="pendiente"` antes de las compuertas de presencia/voz; `revisar` entrega mientras esté pendiente; `_anotar(..., rev=)` ignora recibos de una versión anterior; `_vigente`; `ultimos` se fija en `al_sonar` y solo si la versión sigue vigente, en `_decir` y `_decir_grupo`), `core/agenda_sqlite.py` (`rev` sube al editar texto/cuando/app/al_volver/al_hablar/repite; no al marcar entregas, avisado ni hecho), `core/permisos.py` (`completar_contexto`, `posponer_recordatorio`, `reprogramar_recordatorio`, `completar_recordatorio` en REVERSIBLES: voz verificada o pantalla; desde REMOTO/COLA nunca por voz).

**Pruebas:** `tests/test_regreso_recordatorios.py` (10): persistencia en disco y tras reinicio, regreso durante vídeo → entrega al pausar sin segunda ausencia, fallo de voz con reintento sin repetir tras sonar, sin regreso no avisa, edición con aviso en vuelo no es pisada, `rev` solo con ediciones, «ya lo hice» no ve un aviso que no sonó, permisos. Con el código anterior fallan 6 de 9 de las de comportamiento. Se ajustaron 4 pruebas existentes (`test_completar_contexto`, `test_posponer`, `test_reprogramar`) para que el aviso suene (`al_sonar(True)`) antes de «ya lo hice»; ese es el contrato nuevo, no se debilitó ninguna aserción. Suite: 1369 pasan.

**Limitaciones:** sin probar con presencia real (`hyprctl`), vídeo ni voz; el aviso «de la app» comparte el mecanismo pero tiene menos pruebas que el de regreso; con avisos agrupados todos comparten recibo.

**Reversión:** `git checkout tools/recordatorios.py core/agenda_sqlite.py core/permisos.py tests/test_completar_contexto.py tests/test_posponer.py tests/test_reprogramar.py`; borrar `tests/test_regreso_recordatorios.py` (`rev` en el JSON de la agenda es inocuo).

**Siguiente elegible:** R06.


## R06 — Series y revisión con modelo

Fecha: 2026-12-17. Estado: integrada y verificada con `Procesador` real y modelo simulado; sin probar con el trabajador (Qwen3.5-4B) real.

**Hallazgos verificados:** (1) `Procesador` leía `actual.repetir`, que no existe en `Recordatorio` (es un `dict` con `.get`): la revisión siempre veía `repetir=""` aunque la serie fuese diaria, semanal o mensual. (2) `Vigilante._encadenar` comprobaba y añadía la siguiente ocurrencia bajo un candado de proceso: dos vigilantes (o procesos) a la vez podían duplicarla.

**Cambios:** `core/recordatorios.py` (`repetir_de`: representación canónica «» / «diaria» / «semanal» / «mensual:N»; el día de la semana sale de `cuando`; `Almacen.agregar_siguiente` bajo candado), `core/agenda_sqlite.py` (`agregar_siguiente` en una transacción `BEGIN IMMEDIATE`), `core/trabajos.py` (usa `repetir_de(actual.repite)`), `tools/recordatorios.py` (`_encadenar` usa la operación atómica). `resumir` sigue tocando solo `texto`: `repite`, `cuando` y `serie` no cambian.

**Pruebas:** `tests/test_serie_revision.py` (10): la serie llega al modelo y al esquema (diaria, semanal, mensual:31, sin serie) y se conserva tras revisar; un modelo que devuelve otra serie se rechaza sin tocar nada; negaciones, números y hora sobreviven; 31 → 28 de febrero → 31 de marzo; ocho hilos con dos vigilantes sobre SQLite y sobre JSON dejan exactamente una ocurrencia nueva. Suite: 1379 pasan.

**Limitaciones:** el modelo real no se probó; el modelo solo puede elegir entre opciones que acortan muletillas al principio de la nota. La repetición no es editable por el modelo (decisión de seguridad).

**Reversión:** `git checkout core/recordatorios.py core/agenda_sqlite.py core/trabajos.py tools/recordatorios.py`; borrar `tests/test_serie_revision.py`.

**Siguiente elegible:** R07.


## R07 — Ceder ante la voz con un encargo ya iniciado

Fecha: 2026-12-17. Estado: integrada y medida con STT (Nemotron), TTS (Piper) y llama-server reales; sin una conversación real con un encargo real.

**Hallazgo verificado (medición previa):** G04 solo retenía los encargos NUEVOS durante 45 s de charla. Uno ya iniciado seguía corriendo un paso de modelo de 9 s a 70 s compitiendo con la voz. Con un encargo en marcha al entrar la voz, los turnos (STT→charla→TTS) pasaron de p50 3,38 s / p95 4,01 s (voz sola) a **p50 6,11 s / p95 8,70 s**, 1 pérdida y solo 5 turnos en la misma ventana en vez de 7.

**Cambios:** `llm/llamacpp.py` (`Servidor.congelar/descongelar` con SIGSTOP/SIGCONT; `detener` despierta antes de terminar), `core/trabajos.py` (`debe_ceder`, `punto_de_pausa`, `cediendo`, `paso_cedible`, `TrabajoCancelado`; `liberar_tras_s=20`, `pausa_max_s=600`, `retencion_max_s=900`; `pesados` incluye «recordatorio», que también carga el modelo del trabajador; `ColaTrabajos` se enlaza con su `Procesador`; el encargo usa `paso_cedible` en cada paso de modelo), `core/trabajador.py` (`trabajar(..., pausa=)` antes de cada herramienta), `benchmarks/competencia_recursos.py` (`--voz-entra`, el mismo código de la cola; en el agente `ocupado()` vale desde el wake word hasta el cierre del turno, así que cubre grabación, STT y TTS).

**Comportamiento:** entra voz → se congela el servidor del trabajador (sin CPU, conserva el estado) → si acaba pronto se descongela y el paso sigue donde iba; si la charla pasa de 20 s se detiene (suelta la RAM) y al volver se repite ese mismo paso (el resultado de un paso no se usa hasta que termina; las herramientas son de solo lectura y no se ejecutan dos veces). Cancelar mientras cede lo detiene sin anunciar nada. Un trabajo cede como mucho 10 min en total y uno retenido arranca tras 15 min aunque haya charla.

**Medición (`benchmarks/results/r07_voz_entra.md`, 30 s de voz, 3 pasos de 60 tokens, charla con LFM3-1.7B como en E27):**

| escenario | turnos | p50 (s) | p95 (s) | pérdidas | encargo terminó (s) | RAM pico / al acabar la voz (GB) |
|---|---|---|---|---|---|---|
| voz sola | 7 | 3,38 | 4,01 | 0 | — | 1,95 / — |
| sin ceder | 5 | 6,11 | 8,70 | 1 | 51,7 | 1,99 / 1,94 |
| cediendo | 7 | 3,33 | 3,57 | 0 | 73,3 | 2,04 / 1,62 |

La voz con el encargo cediendo queda igual que sola; el encargo paga +21 s. Al soltar el modelo la RAM baja ~0,3 GB (RSS; el resto del modelo está mapeado).

**Pruebas:** `tests/test_ceder_a_la_voz.py` (10): voz a mitad de un paso lo congela y lo reanuda sin repetir ni detener; charla larga suelta el modelo y repite solo el paso (1 herramienta, sin duplicar); cancelar mientras cede; `punto_de_pausa` bloquea y cuenta; lo ligero no cede; recordatorio cuenta como pesado; sin inanición (tope de cesión y retención); SIGSTOP/SIGCONT sobre un proceso real. La prueba de tope encontró un fallo propio (el tope solo se contaba al terminar la espera): corregido. Suite: 1389 pasan.

**Limitaciones:** medido con el modelo de charla de E27 (LFM3-1.7B), no con Tiny Aya/Bonsai de producción; un solo encargo de prueba y 30 s de voz; no se probó con un encargo real ni con Hyprland. `liberados` cuenta una vez en `punto_de_pausa` y otra en `cediendo`. Si el servidor se mata a mano mientras está congelado, el paso falla y se reintenta como cualquier fallo. «Otros trabajos que carguen modelos»: hoy solo encargo y revisión de recordatorios cargan el modelo del trabajador; memoria y avisos no.

**Reversión:** `git checkout llm/llamacpp.py core/trabajos.py core/trabajador.py benchmarks/competencia_recursos.py`; borrar `tests/test_ceder_a_la_voz.py` y `benchmarks/results/r07_voz_entra.*`.

**Siguiente elegible:** R08.


## R08 — Puerta única de efectos y privacidad

**Hallazgos (verificados en el código):** `core/validacion.py` (esquema, alcance, autorizaciones) solo lo usaban `core/planes.py` y las pruebas; el camino real (`BotGUI.execute_action_and_get_result`) iba de `nombre_canonico` a `permisos.decidir` y al handler sin validar argumentos: un nombre inventado, un argumento de más, un tipo equivocado o un texto de 5000 caracteres llegaban al handler. `es_mencion` no cubría citas ni relatos: «dijiste reinicia el computador» propuesto por el router llegaba hasta `system_reboot`.

**Cambios:** `core/validacion.py` (`coaccionar`: «20»→20 solo si el esquema pide número; límites `minimum/maximum`, `MAX_TEXTO=1000`, sin NUL); `core/permisos.py` (`Permisos.autorizar` = validar + decidir, sin ejecutar nada); `agent.py` (`execute_action_and_get_result` rechaza con `INVALID_ACTION` y registra la acción «rechazada»); `tools/registry.py` (`_MENCION` += dijiste/dijo/escribí/leí, «dile que…», «cómo se/puedo…», ayer/anoche/…).

**Pruebas:** `tests/test_ruta_efectos.py` (35): puerta (nombres inventados, argumentos de más/tipo/alcance/NUL/faltantes), normalización de atajos, orígenes COLA/REMOTO/sin identificar (pantalla negada ⇒ nada), voz ajena, modo sin internet, agente real con handlers espía (inválido/denegado/autorizado una sola vez con argumentos normalizados), 9 menciones/negaciones/citas, confirmación caducada, respuesta que cambia la acción confirmada, router/LLM con evidencia falsa, teléfono (apagar no deja pregunta ni ejecuta), cola (solo herramientas de lectura), consultas locales con `socket` interceptado (cero intentos de red). Suite: 1424 pasan.

**Limitaciones:** voz ajena y teléfono probados con dobles, no con una persona ni un celular reales; endpoints del tablero (`/trabajo`, `/agenda`, `/recuerdo`) ya exigen Host/Origin propios (código existente) y no se reprobaron aquí; repetir tras R09–R12.

**Reversión:** `git checkout core/validacion.py core/permisos.py agent.py tools/registry.py`; borrar `tests/test_ruta_efectos.py`.

**Siguiente elegible:** R09.


## R09 — Comprensión en la ruta real del agente

**Hallazgos:** `core/comprension.py` (F01–F05) y `core/aclaracion.py` (F14) no se importaban desde `agent.py`: solo los usaban pruebas, `core/planes.py` y `local_primero` (F06, ya conectado a `search_web`). Al medir con el corpus negativo de E05 por `chat_and_respond` real, 2 de 24 casos ejecutaban una herramienta: una orden dentro de una cita («Mi jefa me escribió: «Abre Spotify…»») la leía el atajo. Dos fallos de los módulos: `core/aclaracion._CON_PRONOMBRE` tomaba el artículo de «prende la tele» por un pronombre sin referente, y `polaridad` perdía la excepción «ya no quiero charlar» (`_limpiar` quitaba el «ya»).

**Cambios:** `agent.py`: `_turno_comprension` (manejador nuevo, justo después de `agenda` y antes de `mencion`; puede devolver la frase reescrita, que sigue por el resto de manejadores) y `_intencion()` (contexto de sesión, solo en memoria). Hace, en orden: F01/F02 interpreta y guarda la intención; F04 `corregir`; F03 resuelve «pospón/completa… el segundo/el último» sobre los recordatorios que se acaban de oír (`tools.recordatorios._estado["ultimos"]`; un índice fuera de rango pregunta y no actúa); F02 «¿y mañana?» tras clima → «clima en X mañana»; F05 ejecuta solo las cláusulas afirmadas cuando hay otras negadas; F14 se abstiene (LLM sin tools) ante citas/negaciones y pregunta («¿Por cuánto tiempo?», «¿A qué te refieres?») solo si NO hay atajo ni referente. Si `decidir` falla, el turno sigue normal. `core/comprension.py`: `hay_cita`, excepción de «ya no quiero». `core/aclaracion.py`: pronombre solo al final de la orden, más verbos con pronombre pegado.

**Pruebas:** `tests/test_comprension_agente.py` (13): seguimiento con y sin contexto, referencia válida e inválida, autocorrección, orden afirmada + negada, tres aclaraciones, aclaración con referente, fallo de la comprensión y dos mediciones con los corpus completos (24 negativos: cero llamadas indebidas; todos los casos del corpus con atajo siguen llegando a la misma herramienta). Suite: 1437 pasan.

**Limitaciones:** la aclaración no queda esperando la respuesta (la siguiente frase es un turno nuevo); las referencias solo cubren la lista de recordatorios oída; el seguimiento solo hereda clima (la agenda ya lo hacía); lo que decide el router/LLM no pasa por `decidir` (R10 conecta planes); sin voz real.

**Reversión:** `git checkout agent.py core/comprension.py core/aclaracion.py`; borrar `tests/test_comprension_agente.py`.

**Siguiente elegible:** R10.


## R10 — Planes en la ejecución múltiple del agente

**Hallazgo (reproducido en la ruta real antes del cambio):** la frase obligatoria de §8 («Abre Spotify y YouTube, luego dime la hora y averigua qué programas están gastando más memoria») se ejecutaba como DOS acciones: `abrir_spotify` (YouTube se perdía) y `estado_pc` con «dime la hora y averigua…» (la hora se perdía y el diagnóstico no iba a la cola). `core/planes.py` (F08–F11) no lo llamaba nadie desde `agent.py`.

**Cambios:** `agent.py`: `_turno_plan` (manejador nuevo entre `aprendizaje` y `atajo`), `_iniciar_plan`, `_correr_plan`, `_reanudar_plan`, `_paso_de_plan`; `_handle_tool_result` guarda el resultado crudo para verificar el paso. `core/permisos.py`: `PuertaPermisos` (adaptador: el plan no concede permisos, la decisión se toma al actuar en `Permisos.autorizar`, así hay un solo control). Reglas: solo con ≥2 pasos; no arma plan con menciones/citas; «busca perros y gatos» sigue siendo una sola búsqueda; lo no entendido se dice y lo entendido se hace; el plan queda 120 s corregible si se cortó; un plan inválido cae al camino normal.

**Pruebas:** `tests/test_plan_agente.py` (14): la frase obligatoria → `abrir_spotify, open_youtube, get_time, encargar` en orden y sin LLM; fallo intermedio (el dependiente se bloquea y se resume «Hice 1 de 4… Faltó…»); fallo de un independiente no frena a los demás; permiso denegado no ejecuta nada ni continúa; cancelación entre pasos (estados hecho, hecho, cancelado, cancelado); corrección que no repite lo hecho; lo no entendido; 6 casos que no arman plan; cada paso pasa por `Permisos.autorizar`. Al probar salieron dos fallos propios, corregidos: un fallo de paso cancelaba a los independientes (`_fallo` global) y «busca perros y gatos» se partía en dos búsquedas. Suite: 1451 pasan.

**Limitaciones:** los dispositivos son dobles (no se abrió Spotify ni YouTube de verdad); la corrección es por texto en el turno siguiente (no se corrige hablando mientras el plan corre); el resolver de pasos son solo los atajos (un pedazo que solo el router entendería se reporta «no entendí»); el resumen de lo hecho confía en el resultado de la herramienta (`observar` de F10 no está conectado a un efecto real).

**Reversión:** `git checkout agent.py core/permisos.py`; borrar `tests/test_plan_agente.py`.

**Siguiente elegible:** R11.


## R11 — D/G/H: agenda, avisos y monitores

**Hallazgos (verificados en el código y la base real):** (1) Migración D09: `recordatorios.db` tiene 17 recordatorios, igual que `recordatorios.json` (que sigue intacto); se compararon 155 campos y el orden, sin diferencias (la base añade `literal`/`original` y 17 filas de `cambios`). Sin discrepancia que documentar. (2) D4: seis de las siete situaciones ya existían; el **modo silencio explícito no tenía forma de activarse** (`disponible` solo miraba vídeo/pantalla completa). (3) G18: un incidente que escala de «aviso» a «crítico» con la misma clave (batería 19 % → 9 %) se descartaba por «ya anunciado»: el aviso grave nunca se decía. (4) G14/G15 (servicios de casa) son consultas manuales; la supervisión activa son solo los siete monitores de `crear`, y es opt-in (`monitores_activos`, apagado por defecto).

**Cambios:** `core/silencio.py` (`ModoSilencio`, `fin_dicho`: «por una hora», «30 minutos», «hasta las 5»; termina solo; tope de 12 h; solo en memoria, reiniciar lo apaga). `tools/silencio.py` (`activar_silencio`, `terminar_silencio`, órdenes de frase completa), registrado en `tools/__init__.py` y como reversible en `core/permisos.py`. `tools/recordatorios.iniciar`: la disponibilidad de voz del vigilante y de la cola de trabajos suma «no estar en silencio»; la pantalla sigue a la hora. `tools/registry._MENCION` y `core/comprension.polaridad`: «no me hables/molestes/interrumpas/avises» es una orden, no una negación. `core/centro_avisos._registrar`: un incidente más grave que el ya anunciado (o pendiente) se vuelve a decir. Corpus de herramientas: TE-077/TE-078 (66 herramientas, 78 casos).

**Pruebas:** `tests/test_silencio.py` (5: duración y hora, fin automático y tope, atajos y falsos positivos, silencio retiene voz y no pantalla, las siete situaciones D4 incluida suspensión con un solo aviso agrupado) y `tests/test_arranque_monitores.py` (11: centro armado por `crear` con lecturas simuladas — RAM sostenida/recuperación/rearme, red corta vs. larga, batería aviso→crítico→cargador→rearme, sin batería, voz no disponible y una sola vez al volver, recuperado antes de decirse, recibo fallido hasta agotarse, agenda próxima una vez y sin repetir lo entregado, escalada pendiente). Suite completa: **1467 pasan**.

**Limitaciones:** sin sesión de escritorio real, suspensión real ni batería real (D23 y H05/H06 con equipo: pendiente del usuario); el silencio vive en memoria; `MonitorAgenda` guarda lo dicho en memoria, así que tras reiniciar puede repetir un «En N minutos» (ventana de 15 min; los vencidos los entrega el vigilante, que sí persiste); disco y CPU solo se cubren con sus pruebas unitarias (lectura real en `crear`); el monitor de descargas necesita `monitores_activos` (decisión del usuario).

**Reversión:** `git checkout core/centro_avisos.py core/comprension.py core/permisos.py tools/__init__.py tools/recordatorios.py tools/registry.py benchmarks/corpus/herramientas_ejecucion.json tests/test_corpus_herramientas.py tests/test_evaluar_herramientas.py`; borrar `core/silencio.py`, `tools/silencio.py`, `tests/test_silencio.py`, `tests/test_arranque_monitores.py`.

**Siguiente elegible:** R12.


## R12 — Memoria, preferencias, pantalla, sincronización y fallos en las entradas reales

**Hallazgos (búsqueda de usos reales en `agent.py`, `core/`, `tools/`, `ui/`, `remoto/`):** J01–J03 y C13 ya estaban en la ruta real (tablero con `memoria_tipos` y `transcripciones`, probados con servidor de verdad). Sin uso real: `preferencias` (J06), `proveedores` (J07), `llavero` (J09), `captura`/`pantalla` (J14/J15), `sincronizacion` (J18), `fallos` (J19). Además, J02 no se cumplía en la práctica: `memoria_larga.recordar` guardaba todo con procedencia «desconocida» y confianza baja.

**Cambios:** J19: `fallos.registrar_seguro` (nunca lanza; apagable con `fallos_registro`) llamado desde el turno, el bucle principal, el router, la búsqueda de memoria, los tools, el vigilante de recordatorios y los monitores; `fallos.db` y `preferencias.db` ya no se escriben en la raíz durante las pruebas (fixture en `tests/conftest.py`; antes las rutas por defecto se fijaban al definir la función). J09: `agent.avisar_claves_en_config` en `preparar()`. J14/J15: `tools/pantalla.py` (`leer_pantalla`), clave `captura_permitida` (apagada), `Permisos` lo trata como no reversible (pide pantalla cada vez); `comprension.polaridad` ya no toma «qué dice la pantalla» por una cita. J06: `tools/rutinas.py` (`confirmar_rutina`, `rechazar_rutina`, `mis_rutinas`) y `BotGUI._observar_rutina` tras acciones tuyas (no de la cola ni del celular); la propuesta se dice al terminar el turno. J18: `POST /sincronizar` en `remoto/servidor.py` (JSON, hasta 50 operaciones, mismas comprobaciones de Host/Origin/par) y `BotGUI._crear_desde_celular` (pendiente → agenda, encargo → cola, una sola vez, un fallo no rompe la sincronización); clave `sincronizacion_db`. J02: `memoria_larga.recordar` guarda procedencia por origen. J07: guardia en `tests/test_proveedores.py` (ningún camino llega a un servicio remoto de modelos). Corpus de herramientas: TE-077…TE-082 (70 herramientas, 82 casos); el clasificador F01 reconoce las órdenes de silencio y rutinas.

**Pruebas:** `test_fallos_integrados` (3), `test_llavero_integrado` (2), `test_pantalla_integrada` (5), `test_rutinas_integradas` (6, incluida la ruta del agente con origen COLA/REMOTO), `test_sync_agente` (2), `test_remoto` +2 (HTTPS real: reenvío sin duplicar efecto, conflicto, validaciones, 415/403/404), `test_memoria_tipos` +1, `test_proveedores` +1. Suite: **1489 pasan**.

**Limitaciones:** J07 no se migró: hoy no existe ningún proveedor remoto y J08–J13 solo se habilitan a petición; el contrato y su guardia quedan listos. J18: solo la creación tiene efecto en el portátil (cambiar/borrar quedan en la base de sincronización) y `celular.js` aún no usa el endpoint (falta el cliente en la página). J06: las rutinas confirmadas solo se listan; nada actúa por ellas. J14: probado con OCR y captura simulados; la captura real con `grim` y el permiso por pantalla real no se ejercitaron (no se activó `captura_permitida`). Tablero y portal sin verificar en navegador ni en celular real; instalación PWA sin probar.

**Reversión:** `git checkout agent.py core/fallos.py core/preferencias.py core/memoria_larga.py core/config.py core/permisos.py core/comprension.py core/centro_avisos.py tools/decorator.py tools/recordatorios.py tools/__init__.py remoto/servidor.py tests/conftest.py .gitignore`; borrar `tools/pantalla.py`, `tools/rutinas.py` y las pruebas nuevas.

**Siguiente elegible:** R13.


## R13 — Aceptación integrada

**Qué se hizo:** `tests/test_aceptacion_integrada.py` (6): un día completo por las entradas reales (`chat_and_respond`, `atender_remoto`, `Vigilante` real con reloj simulado, agenda SQLite en disco, reinicios que olvidan lo «en vuelo»). Cubre agenda + recuerdo tras reinicios sin duplicar, silencio D4, ausencia/regreso, denegación (celular y pantalla), plan, encargo y error de herramienta con registro J19. Se repitió R08 (`test_ruta_efectos`, 35 pruebas) y D4 (`test_silencio`, `test_recuperacion`, `test_agenda_vista`): todo pasa. Revisión con el grafo (`detect_changes`, riesgo 0.83 por tocar `CentroAvisos`, `Vigilante` y el servidor del portal): los «huecos» que marca (`revisar`, `_registrar`, `entregar`) se ejercitan con `test_arranque_monitores` y `test_centro_avisos` por llamada indirecta que el grafo no ve. Una regresión por cada fallo reproducido en R08–R12 (escalada de batería, `ahora`-fijo de `fallos`/`preferencias`, «qué dice la pantalla» como cita, «no me hables» como negación, procedencia desconocida) ya está en su prueba.

**Requiere aún hardware o el usuario:** voz real y parlantes (R03–R05, R09, R10), conversación real con un encargo (R07), suspensión/batería/sesión de escritorio real y H05/H06 con reproductor real (R11/D23), navegador y celular reales para tablero y portal (R12), activar `monitores_activos` y `captura_permitida` (decisión suya).

**Limitaciones:** el reloj del escenario sigue al real al crear recordatorios por voz (los tools usan `datetime.now()`); `atender_remoto` se probó con permisos dobles.

**Reversión:** borrar `tests/test_aceptacion_integrada.py`.

**Siguiente elegible:** R14.


## R14 — Audio: estado y bloqueo

**Verificado hoy:** `config/pipewire/bmo-echo-cancel.conf` y `~/.config/pipewire/pipewire.conf.d/bmo-echo-cancel.conf` son idénticos (`monitor.mode = false`, nombre `bmo_ec_source` intacto); `pactl` ve `bmo_ec_source` y el monitor del sink. `test_bus`, `test_flujos_audio` y `test_recuperacion_audio`: 26 pasan (A10 propietarios y A11 recuperación con `stream_factory`, sin hilos duplicados).

**Bloqueado (necesita al usuario):** (1) probar rutas de salida controladas con monitor requiere cambiar PipeWire; no se toca sin autorización y con el retorno ya documentado (copiar el `.conf` anterior y reiniciar `pipewire` y `pipewire-pulse`). Línea a probar primero: abrir la salida del agente por `default` o por nombre en vez de `pulse`, sin tocar PipeWire. (2) A11 con un dispositivo físico desenchufado. (3) A12: 60 min de reproducción con Spotify, YouTube, juegos y auriculares y evaluación del oyente.

**Reversión:** nada cambió en esta fila.

**Siguiente elegible:** R15 (R16 y R17 dependen de R14).


## R15 — Auditoría del corpus de 50 y de 200

**Cambios:** `benchmarks/auditar_corpus.py`: `--perfil 50|200` (por omisión 50, igual que antes); con 200 los tipos esperados y los textos salen de `orion.tsv` y `frases.txt` solo avisa de que cubre las primeras 50; `manifiesto` (cada WAV con registro y huella PCM igual a la de `particiones.json`, sin huellas repetidas); `espontaneo` (tomas, WAV, formato, utilizables ≥3 palabras, descartadas, sin copiar frases); aviso si la reserva repite referencias del plan. Ningún audio se publica: los WAV y `espontaneo/` siguen ignorados por git.

**Resultado real (`--perfil 200`): OK.** 200 WAV legibles de 16 kHz mono int16 (594 s), 0 duplicados de audio, plan 200/200 con audio, 33 espontáneas = 30 utilizables y 3 descartadas (las ya excluidas en C04), reserva de 25 casos de texto intacta. Con `--perfil 50` sigue marcando las 150 tomas nuevas como discrepancia, a propósito.

**Hallazgo corregido:** `particiones.json` solo tenía las 50 primeras tomas. `particionar_corpus --escribir` lo completó: 50 entrenamiento + 150 validación (las nuevas son una sola sesión, así que no se reparten). Coincide con la referencia de validación de 150 tomas de la guía. La evaluación independiente sigue vacía hasta una sesión nueva.

**Hallazgo abierto:** `orion_reserva.tsv` R09 «no apagues el computador» es el caso 200 del plan, ya grabado. Para usar la reserva como evaluación independiente hay que cambiarla o descartar R09; no se modificó.

**Pruebas:** `tests/test_auditar_corpus.py` +5. Suite: 1499 pasan y 1 fallo intermitente de `test_remoto::test_texto_ida_y_vuelta_por_https` solo con la suite completa cargada (aislado, 3 de 3 pasan); a vigilar.

**Pendiente C03/C04:** C03 dependía de A12 (bloqueada en R14) aunque las tomas ya existen; C04 quedó en 30 utilizables.

**Reversión:** `git checkout benchmarks/auditar_corpus.py benchmarks/corpus/particiones.json tests/test_auditar_corpus.py`.

**Siguiente elegible:** R16 depende de R14 (bloqueada) → siguiente sin bloqueo: R19.


## R19.a — Viabilidad de Gemma 4 E2B/E4B (solo investigación)

**Alcance:** 2026-12-17. No se descargó nada, no se tocó código ni configuración ni ningún modelo del perfil. R19.b y R19.c siguen pendientes (R19.b necesita tu autorización de descarga; la guía además ata R19 completo a R07).

**Fuentes verificadas (Hugging Face, oficial `google/`, no gated, 2026-12-17):**

| | E2B IT QAT Q4_0 | E4B IT QAT Q4_0 |
|---|---|---|
| Repositorio | `google/gemma-4-E2B-it-qat-q4_0-gguf` | `google/gemma-4-E4B-it-qat-q4_0-gguf` |
| Revisión | `675cff42a74c774d6cb76f76d8eacb49b48c9b93` | `4b4a2c1d584be7264f87aac328a1bc739ce81b6c` |
| Pesos | `gemma-4-E2B_q4_0-it.gguf` 3,35 GB | `gemma-4-E4B_q4_0-it.gguf` 5,15 GB |
| Proyector (audio+imagen) | `gemma-4-E2B-it-mmproj.gguf` 987 MB | `gemma-4-E4B-it-mmproj.gguf` 992 MB |
| Licencia | Apache 2.0 (la ficha enlaza `ai.google.dev/gemma/docs/gemma_4_license`) | igual |
| Parámetros | 2,3 B efectivos (5,1 B con embeddings por capa) | 4,5 B efectivos (8 B con embeddings) |
| Capas / contexto / vocab. | 35 / 128 K / 262 K | 42 / 128 K / 262 K |
| Modalidades | texto, imagen, audio (codificador de audio ~300 M) | igual |

Lo que NO se pudo verificar: SHA-256 (la página no lo muestra; se comparará al descargar, como en E09) y la licencia es la que declara la ficha; conviene leer el texto de `gemma_4_license` antes de usarlo, porque la etiqueta Apache 2.0 y un enlace a una licencia propia de Google conviven en la misma ficha.

**Compatibilidad con el motor local (`llama.cpp` `c1d3746`, leído en el código):** existe `LLM_ARCH_GEMMA4` (`src/models/gemma4.cpp`), con embeddings por capa (`per_layer_tok_embd` se carga `TENSOR_READ_LAZY`, es decir, por mmap: solo se vuelven residentes las páginas que se consultan); plantilla especializada `peg-gemma4` en `common/chat.cpp` (llamadas a herramientas incluidas); `tools/mtmd` tiene preprocesador de audio `gemma4a`. Es **soporte en el código, no una prueba de carga**: sigue sin comprobarse que este GGUF exacto cargue, que la plantilla produzca el formato esperado ni que las llamadas estructuradas funcionen. Es la comprobación de R19.b.

**Razonamiento:** la ficha lo activa con `<|think|>` al inicio del sistema; sin él, no piensa. Muestreo recomendado `temperature 1.0, top_p 0.95, top_k 64`. El historial no debe llevar el pensamiento. Hay que fijarlo apagado (latencia de voz) y comprobar que `llamacpp.py` no lo active por plantilla.

**Estimación de memoria (NO medida; los tamaños en disco no predicen el consumo):**

| Modelo | Disco | Pesos residentes esperados | + KV y búferes | Lectura |
|---|---|---|---|---|
| Bonsai 2B ternario (router/tools) | 0,55 GB | ~0,6 GB | pequeño | ya en uso |
| Tiny Aya Global 3B Q4_K_M (charla actual) | 2,14 GB | ~2,2 GB | ~0,3 GB | ya en uso |
| Qwen3.5-4B Q4_K_M (trabajador/referencia) | 2,74 GB | ~2,8 GB | ~0,3 GB | ya en uso |
| **Gemma 4 E2B Q4_0** (sin proyector) | 3,35 GB | 1,5–3,4 GB según cuánto de los embeddings por capa se toque | ~0,1–0,3 GB (ventana de 512 en la mayoría de capas) | cabe; ~+1,2 GB sobre Tiny Aya en el peor caso |
| **Gemma 4 E4B Q4_0** (sin proyector) | 5,15 GB | 2,8–5,2 GB | ~0,2–0,4 GB | solo reemplazando a la charla y sin trabajador simultáneo |

Con RAM habitual de 6 GB y máximo de 8 GB: E2B solo cabe como **sustituto** de la charla (no como cuarto modelo residente). E4B en el peor caso consume por sí solo la mitad del presupuesto habitual y hace casi imposible convivir con STT + TTS + router + trabajador (E27 ya mostró que la CPU, no la RAM, es el cuello: charla 1,8→10,7 s en uso conjunto); su velocidad de decodificación en la i5-12500H sería menor que la de E2B. Por eso E4B es candidato condicional: solo si E2B muestra una mejora medible.
Los proyectores (~1 GB) quedan fuera de R19.b: añaden RAM y solo importan para R19.c.

**Modelos grandes de la familia (documentados contra §1, sin descargar):** pesos completos aunque sea MoE. 12B unificado (11,95 B): ~6,7 GB a ~4,5 bit/peso solo de pesos (estimación por parámetros, no artefacto verificado) → supera el habitual de 6 GB con todo lo demás cargado; descartado para el perfil continuo. 26B A4B (25,2 B totales, 3,8 B activos): ~14 GB de pesos → fuera de §1 incluso en el máximo de 12 GB. 31B denso (30,7 B): ~17 GB → fuera. No se probarán salvo decisión nueva del usuario.

**Espacio:** `/home` 23 GB libres (90 % usado). E2B texto: 3,35 GB; E2B + proyector: 4,34 GB; E4B texto: 5,15 GB; E4B + proyector: 6,14 GB. Ambos con proyectores: 10,5 GB.

**Propuesta de descarga (E2, a autorizar; una sola tanda):**
1. `gemma-4-E2B_q4_0-it.gguf` (3,35 GB) en `models/llm/` — recomendada.
2. `gemma-4-E4B_q4_0-it.gguf` (5,15 GB) — **opcional y no recomendada ahora**; solo tras ver el resultado de E2B.
3. Los proyectores no se piden hasta R19.c.

**Criterio de reemplazo:** ningún modelo se reemplaza sin mejora medible (§7). Gemma 4 solo compite por la charla (y, si procede, resumen/trabajador); el router sigue en Bonsai/`router_bmo`. La puntuación publicada no cuenta.

**Reversión:** esta unidad solo añade texto. `git checkout docs/orion/PROGRESO.md docs/orion/TAREAS.md`.

**Siguiente elegible:** R19.b queda **bloqueada por tu autorización de descarga** (y por R07, que ya está medida). Siguiente sin bloqueo: R20 (parte de generar datos, depende de R16 → R14 bloqueada) y R21 (depende de R12, hecha).

**Descarga autorizada (2026-12-17):** el usuario autorizó solo `gemma-4-E2B_q4_0-it.gguf` (3 349 516 256 bytes, SHA-256 publicado `fa401b55…c6634`, revisión `675cff42…`). La red va a ~50–350 KB/s: `curl` se cortó (error 56) tras 229 MB y se relanzó con `hf download … --local-dir models/llm` (reanudable; deja `models/llm/.cache/huggingface/download/*.incomplete` hasta terminar). Hasta que termine y el SHA-256 coincida, R19.b no puede empezar. Si hay que cancelar: `pkill -f "hf download"` y borrar `models/llm/.cache`.


## R21 — DeepSeek (J08, J10–J13) con transporte simulado

**Alcance:** 2026-12-17. DeepSeek opcional, apagado por defecto. Solo transporte simulado: **no se hizo ninguna llamada real, no hay clave guardada** (una prueba real exige tu petición expresa).

**Cambios:** `core/deepseek.py` (nuevo), `_turno_deepseek`/`_consultar_deepseek` en `agent.py` (después de `pregunta`, antes de `agenda`), claves `deepseek_*` en `DEFAULT_CONFIG`, `deepseek_uso.json*` en `.gitignore`, guardia de `tests/test_proveedores.py` ajustado (DeepSeek solo puede vivir en `core/deepseek.py`).
- **J08:** `DeepSeek(Proveedor)` remoto (`local=False`) sobre el contrato de J07. API oficial verificada: `POST https://api.deepseek.com/chat/completions`, `Authorization: Bearer`, modelos `deepseek-flash`/`deepseek-v4-pro`, `thinking: disabled`, `usage.total_tokens`. Cuerpo mínimo: un solo mensaje de usuario, sin sistema, historial, audio ni herramientas. Errores traducidos (HTTP, tiempo agotado, caída, respuesta malformada o vacía, sin clave) sin la clave ni el texto. La clave se lee del llavero en cada envío y no se guarda en el objeto.
- **J10:** solo «consulta esto con DeepSeek, …» **al principio** del turno (también «consúltale/pregúntale a DeepSeek»). Cita, negativa («no consultes…»), mención en medio y un turno posterior van al camino local. Sin pregunta: pide la pregunta; apagado: «no envié nada».
- **J11:** vista previa hablada con lo que saldría; correos, claves, URL, rutas personales, IP y números largos se omiten por defecto («envíalo completo» los incluye; «no/cancela» o callar no envía). El cuerpo transmitido debe ser byte a byte el aprobado (SHA-256); si no, `CuerpoDistinto` y no se gasta cupo. La aprobación caduca (`pregunta_ventana_s + 10`).
- **J12:** `Presupuesto` en `deepseek_uso.json` (solo contadores): 10 consultas y 20 000 tokens por día, 1 500 por consulta; se comprueba antes de pedir permiso y otra vez al enviar, el cupo se reserva antes (un envío fallido también cuenta) y los tokens reales se suman después. Sobrevive a reinicios, se renueva al día siguiente y un archivo corrupto se reinicia.
- **J13:** con `socket.connect` y el llavero prohibidos, crear el servicio, detectar frases y atender turnos normales no tocan red ni llavero; activado sin clave falla sin red.

**Hallazgos corregidos al probar:** `Registro.invocar` convierte todo fallo en `SinProveedor` y perdía el motivo, así que el registro solo hace de puerta de permiso y se invoca al proveedor directo; una IP se contaba también como «número largo» (ahora cada fragmento cuenta una vez).

**Límites:** nunca se probó contra el servicio real; el texto de la licencia/condiciones de DeepSeek y su política de datos no se revisaron (hacerlo antes del primer uso real); la estimación de tokens es una cota sin tokenizador; la respuesta de DeepSeek se dice en voz alta y entra a la memoria de sesión como cualquier turno.

**Pruebas:** `tests/test_deepseek.py` (48) y `tests/test_deepseek_agente.py` (9, por `chat_and_respond`). Suite: 1557 pasan.

**Reversión:** quitar `core/deepseek.py`, las dos pruebas, `_turno_deepseek`/`_consultar_deepseek` y su línea en `chat_and_respond`, las claves `deepseek_*` de `core/config.py`, y restaurar `tests/test_proveedores.py`.

**Siguiente elegible:** J04/J05 (FTS5 contra embeddings) necesitan un modelo de embeddings local que no está descargado; J16 depende de J15 y de pantallas autorizadas; H14 es opcional. Siguiente sin bloqueo: R20 (generación de datos, depende de R16/R14) o la descarga de E2B para R19.b.


## R21 — J04/J05: FTS5 contra embeddings

**Alcance:** 2026-12-17. Banco reproducible y medición con lo que ya hay en `models/llm/`; **no se descargó nada**.

**Cambios:** `benchmarks/corpus_recuperacion.py` (60 recuerdos y 60 consultas ficticias, 30 literales y 30 paráfrasis), `benchmarks/benchmark_recuperacion.py` (FTS5 real de `core/memoria_larga` contra `llama-embedding` con media de estados), `benchmarks/results/recuperacion.{md,json}`, `tests/test_benchmark_recuperacion.py` (4). Sin cambios en el agente.

**Resultado** ([tabla](../../benchmarks/results/recuperacion.md)): FTS5 acierta 30/30 literales y 1/30 paráfrasis en 0,3 ms. Tiny Aya, Qwen3.5-2B y LFM3-1.7B como embeddings aciertan 0–10/30 en paráfrasis y 10–20/30 en literales, a 1–5 s por consulta. Una búsqueda híbrida (FTS5 y, solo si no hay coincidencia, embeddings) mantendría los 30/30 literales y ganaría como mucho ~10/30 paráfrasis a un coste de segundos y de cargar un modelo de 2–3 GB: no compensa.

**Decisión J05:** no se activa ningún índice alternativo (criterio: mejora reproducible). `memoria_larga.buscar` sigue en FTS5. La simulación de «índice ausente → búsqueda local» no aplica mientras no exista el índice alternativo.

**Límites:** el candidato que sí importa (un modelo de embeddings «especializado») no se midió. RAM: la columna del script no es fiable y no se usó. La medición corrió con una descarga de red activa (CPU compartida).

**Candidatos para pedir autorización (no descargados; tamaños según Hugging Face, sin SHA verificado):**
1. `multilingual-e5-small` GGUF (MIT; ~0,1–0,2 GB; repositorios de terceros, no el oficial de `intfloat`): el más pequeño.
2. `ggml-org/bge-m3-Q8_0-GGUF` (MIT; `bge-m3-q8_0.gguf`, unos 0,6 GB): más fuerte en español, 4–5× más grande.
3. `ggml-org/embeddinggemma-300M-GGUF` (`embeddinggemma-300M-Q8_0.gguf`, ~0,66 GB): sin licencia en la ficha de la API; habría que leer los términos de Gemma.
Con cualquiera se repite `benchmark_recuperacion.py --modelo <gguf>`; si en paráfrasis llega a ≥ 70 % top3 con ≤ 200 ms por consulta y ≤ 0,7 GB, se diseñaría J05 (índice local con retorno automático a FTS5 si falta).

**Reversión:** borrar los cuatro archivos nuevos y `benchmarks/results/recuperacion.*`; no hay cambios de código del agente.

**Siguiente elegible:** J04 queda a la espera de tu autorización de una de las descargas anteriores (mismo cuello que E2B: la red). Sin bloqueo: nada de R21 salvo H14 (opcional, exige decisión tuya). Siguientes filas: R20 depende de R16→R14 (bloqueada) y R22 es la entrega.

## H14 — Panel manual de Spotify (17 dic 2026)

Implementado en `panel_spotify/` (`api.py`, `__main__.py`), aislado de la voz: no importa `core`, `tools`, `llm`, `audio`, `agent` ni `remoto`, y nadie lo importa (lo comprueba `tests/test_panel_spotify.py`). Flujo oficial **Authorization Code con PKCE** (verificado hoy en la documentación: sin secreto de cliente, `S256`, redirección de bucle local `http://127.0.0.1:8765/callback`), permisos mínimos `user-read-playback-state` y `user-modify-playback-state`, listado de dispositivos y `PUT /v1/me/player` con `device_ids` y `play` (solo se admite un dispositivo; solo Premium). El token se guarda en `~/.config/orion-spotify/token.json` con permisos 0600, fuera del repositorio; el servidor escucha solo en 127.0.0.1 y escapa el HTML. Errores 401, 403 y 5xx dan mensaje claro; 401 borra la sesión. **13 pruebas con transporte simulado, suite completa en verde; no se hizo ninguna llamada real ni se leyó ninguna credencial.**

**Lo que te toca (no lo hago yo):** 1) crear tu Client ID en Spotify for Developers (nivel Personal) con la redirección `http://127.0.0.1:8765/callback`; 2) guardarlo en `~/.config/orion-spotify/client_id` o en la variable `SPOTIFY_CLIENT_ID`; 3) bloquear el acceso del agente a `~/.config/orion-spotify/` con una regla de denegación de lectura en los permisos de Claude Code (es un ajuste de seguridad tuyo); 4) lanzar `./venv/bin/python -m panel_spotify` y probar a mano. Estado real: **implementada y verificada, no validada** hasta esa prueba.

**R21 · J04 — multilingual-e5-small (17 dic 2026):** descargado y verificado (`models/embeddings/multilingual-e5-small-q8_0.gguf`, SHA-256 coincide con el de Hugging Face), pero **no carga** con el `llama.cpp` del proyecto: «bert model needs to define token type count» (conversión de un tercero, `cstr`, con metadatos incompletos). Descartado como candidato salvo que se reconvierta; no se probó la variante F32 de 476 MB por el mismo origen. `benchmark_recuperacion.py` ahora aplica los prefijos de consulta y documento y el pooling propio del GGUF a los modelos e5, bge-m3 y EmbeddingGemma. Quedan por medir EmbeddingGemma-300M y bge-m3 (ambos de `ggml-org`).

## Auditoría 2 y R21 · J04/J05/J16 (17 dic 2026)

Estado: **implementado y verificado** con pruebas; **no validado** con uso real (requiere tu voz y tu equipo). Suite completa: 1671 pasan. Ninguna llamada real a DeepSeek, ningún dato móvil gastado, ninguna captura de pantalla real.

### Correcciones de la auditoría

- **P0 consentimiento DeepSeek** (`core/deepseek.interpretar`): gramática estricta de la frase completa. Negaciones, cancelaciones, dudas, preguntas, «espera/pero/mejor», correcciones y cualquier palabra desconocida bloquean o no cuentan como respuesta; solo un afirmativo inequívoco autoriza. Además `responder` exige voz verificada y rechaza el origen remoto, y una confirmación vieja no sirve (la pregunta se cierra al tomarla). Pruebas en `tests/test_deepseek.py` y `tests/test_deepseek_agente.py` (por `chat_and_respond`).
- **P0 sin internet** (`core/red.py`): `internet=False` manda sobre `deepseek_activo=True`. `Servicio.enviar` falla antes de reservar presupuesto; búsquedas (`fuentes`, `paginas`), Google, `abrir_url`, sitios web, YouTube y `abrir_univalle` dicen «Estás en modo sin internet». La TV y la red doméstica siguen permitidas. `tests/test_sin_internet.py` (6).
- **P1 descargas durante el apagado** (`core/descargas.py`, `core/trabajos.py`): el id de una descarga es `ruta#inodo`; al reiniciar, el monitor concilia los eventos `esperando` cuyo parcial ya no existe (solo si la carpeta es legible), detecta archivos reemplazados y no declara «cancelada» una carpeta ilegible. `tests/test_descargas_reinicio.py` (7, archivos y cola SQLite reales).
- **P1 puerto de Spotify**: el panel usa 8766 y se niega a arrancar en 8765 (el tablero). `docs/orion-uso.md` trae la redirección nueva `http://127.0.0.1:8766/callback`; si ya creaste el Client ID con 8765, **añade 8766 en Spotify for Developers**. Prueba con ambos servidores a la vez.

### R19.d — gestor de descargas
`core/descargador.py` + `tests/test_descargador.py` (17, servidor HTTP local y archivos sintéticos). `aria2c` no está instalado; se resolvió en Python. `scripts/cola_descargas_r21.py` quedó reescrito sobre él (`--permitir-medida`, `--presupuesto-mb`, `--prioridad`, pausa con `touch logs/descargas.pausa`) pero **no se lanzó**: la instancia original (pid 611004) sigue bajando Gemma 4 E2B (~77 %, lenta) y no tiene `flock`. Cuando termine, la cola nueva puede encargarse del proyector y de Nemotron.

### J04/J05 — memoria semántica
Medición: [recuperacion_j05.md](../../benchmarks/results/recuperacion_j05.md) (98 memorias, 102 consultas, reproducible en 2 corridas).

| | FTS5 | EmbeddingGemma 300M Q8 | BGE-M3 |
|---|---|---|---|
| Literal top1 | 27/30 | 26/30 | similar |
| Paráfrasis top1 | 1/30 | 23/30 (top3 29) | similar |
| Colombiano top1 | 0/10 | 6/10 (top3 9) | similar |
| Negaciones | 3/16 | 14/16 | similar |
| Latencia caliente | 0,3 ms | ~60 ms | más lenta |
| RAM | — | ~115 MiB | ~200 MiB |

La híbrida RRF **empeora** la paráfrasis (8–12/30) y no se adopta. Los contradictorios no se resuelven por ranking (hace falta la fecha en el prompt). Multilingual E5 Small sigue sin cargar (falta `token_type_count` en el GGUF); no se volvió a descargar.
**J05 integrada** (`core/memoria_semantica.py`, claves `memoria_semantica*` en `config.py`): vectores en la misma base con borrado por trigger, reindexado por huella del modelo, filtros de visibilidad/privacidad, servidor perezoso que se apaga por inactividad y **retorno automático a FTS5** si falta el modelo, falla o no hay vectores. 10 pruebas (incluida una con el modelo real). Falta validarla con el agente vivo. Reversión: `"memoria_semantica": false`.

### J16 — visión
[vision.md](../../benchmarks/results/vision.md), imágenes sintéticas: OCR 7/10 en 0,84 s; LFM3-VL-2B 9/10 sin razonamiento (10/10 con él), ~4,6 s por CPU, 552 MiB. **No integrada**: se mantiene el orden accesibilidad → OCR → VLM solo si el OCR no da texto útil o la pregunta es visual. Hace falta tu petición expresa para tocar tu pantalla.

### Pendiente / te toca
- R19.b (Gemma 4 E2B contra Tiny Aya, Qwen3.5-2B/4B, LFM3-1.7B y la hoja a ciegas) en cuanto aparezca «completo y verificado»; no se cambia el modelo sin mejora demostrada. No se descargó E4B ni nada más.
- R14 sigue bloqueada (PipeWire y pruebas físicas); R16–R18, R20 y R22 siguen por orden de dependencias.
- Probar tú: confirmar/negar DeepSeek por voz, modo sin internet, memoria semántica con frases tuyas, panel de Spotify en 8766.

## R19.b — Gemma 4 E2B, texto primero (17 dic 2026)
`gemma-4-E2B_q4_0-it.gguf` terminó y verificó (3 349 516 256 bytes, «completo y verificado» 17:03:27). Se corrió `benchmark_charla.py` (mismo `PROMPT_CHARLA`, 12 frases, CPU `ngl=0`) contra Tiny Aya: [charla_gemma4.md](../../benchmarks/results/charla_gemma4.md).

| modelo | arranque s | TTFT mediana s | tok/s | terminan en «?» |
|---|---|---|---|---|
| Gemma 4 E2B Q4_0 | 21,9 | 0,51 | 6,9 | 1/12 |
| Tiny Aya Global 3B | 3,1 | 0,77 | 10,0 | 8/12 |

Lectura: Gemma contesta con más naturalidad y casi sin la pregunta de cierre; es ~30 % más lenta por token y arranca 7 veces más lento. **Limitaciones**: se midió con la descarga del proyector compitiendo por CPU/disco; la columna RAM (VmRSS ~0,34 GB) subestima porque el GGUF va mapeado en memoria, no vale para decidir; falta la calificación a ciegas ([hoja](../../benchmarks/results/charla_gemma4_ciega.md), te toca) y la prueba conjunta con el resto de Orión. **No se cambia `charla_modelo`**: Gemma queda como candidata. Sin ensayar herramientas, trabajador ni proyector.

## J05.b — Memoria temporal y contradicciones (17 dic 2026)
Implementado con pruebas: `reemplazar` (conserva el recuerdo anterior en el historial, lo saca de FTS5, vectores y listados; el nuevo hereda tipo/alcance y apunta a lo que sustituye), `posibles_contradicciones` (recuerdos muy parecidos por el índice semántico, **solo propone**: nunca sustituye solo) y `con_fechas` (con ≥2 recuerdos, el más reciente primero con «dicho en mes año» y la nota «si dos se contradicen, vale el más reciente»; ya conectado en `BotGUI._con_recuerdos`). Columnas nuevas `actualizado` y `reemplazado_por`. **Falta**: la frase de voz que dispara la pregunta de confirmación («¿ya no trabajas en X?») y medirlo con las contradicciones del corpus J05 (hoy 1/6 por ranking); la fecha en el prompt aún no se evaluó con el LLM real. Suite: 1 681 pruebas.

### R19.b — calificación a ciegas de Gemma 4 E2B (17 dic 2026)
Hoja calificada por el usuario ([charla_gemma4_ciega.md](../../benchmarks/results/charla_gemma4_ciega.md), clave en `charla_gemma4_clave.json`), 12 respuestas por modelo: **Gemma 4 E2B 3,50 · Tiny Aya 2,92**. Notas del usuario: Tiny Aya inventó datos sobre Grupo Niche (1) y Gemma también inventó un dato histórico de guitarras (2); Gemma repite el rasgo «misterio/café» y a veces se excede con preguntas o curiosidades. Diferencia de 0,58 con n = 12: **favorece a Gemma pero no es concluyente**, y cuesta ~30 % de velocidad y 7× de arranque. Decisión: sin cambio de `charla_modelo` hasta la prueba conjunta (R07) y la de herramientas/trabajador.

## R14 — Rutas de salida medidas con PipeWire (17 dic 2026, con tu autorización)
**Retorno documentado antes de tocar nada**: copia de `bmo-echo-cancel.conf` y de `wireplumber.conf.d/` en `config/pipewire/respaldo-2026-12-17/`; volver = copiar el `.conf` y `systemctl --user restart pipewire pipewire-pulse wireplumber`.

**Prueba** (`scripts/probar_rutas_salida.py`, escribe SILENCIO: no tocó el volumen —la salida sigue en 0 % silenciada—, y registra a qué sink se conecta cada ruta). Se cambió `monitor.mode` a `true`, se reinició PipeWire, se midió y **se revirtió** (diff idéntico al del repositorio, `bmo_ec_sink` y `bmo_ec_source` de nuevo presentes, 4/6 rutas abren como al inicio).

| ruta | `monitor.mode=false` (vigente) | `monitor.mode=true` |
|---|---|---|
| `None` / `default` / `pipewire` | abren, sin subdesbordes, van a la salida real | abren, sin subdesbordes, van a la salida real |
| `pulse` | abre, va a `bmo_ec_sink` (ruta del AEC) | **FALLA** (`Input/output error` de ALSA) |
| JACK por nombre | no abre (tasa 22 050 no válida, no es ruta del agente) | igual |

Causa del «sin voz» que obligó a revertir: en modo monitor el agente seguía abriendo `pulse`. Con `bmo_ec_source` la captura sí funciona en ambos modos. **Cambio de código**: `aplicar_aec` usa `default` cuando no existe `bmo_ec_sink` (`core/config.py`, pruebas actualizadas). El perfil instalado sigue siendo `monitor.mode = false`; la comparación de rechazo de eco (39/49 dB del modo monitor) ya estaba medida y puede reevaluarse ahora con salida válida.

**Sigue necesitando a la persona** (no se hizo): A09 acústico con música/vídeo (hay que subir el volumen; hoy está en 0 % silenciado) con `eco_orion`, A11 con un dispositivo físico desenchufado, y A12 (60 min con Spotify, YouTube, juegos y auriculares, evaluación de oído).
