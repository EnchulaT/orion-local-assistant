# Orión en el portátil

## Primer turno

Desde la raíz del repositorio, con el entorno y los modelos instalados, ejecutá
`bash start_agent.sh`. Esperá el mensaje `[INIT] Orión activo`. Decí «Orión»,
esperá la señal de escucha y preguntá «¿qué hora es?». Para probar el televisor,
repetí la activación y decí «Enciende el televisor». Si aparece una solicitud
de permiso, revisá la acción antes de aceptarla. El mensaje «todavía no responde»
indica que se envió la señal sin poder confirmar el encendido. Usá Ctrl+C
en la terminal para cerrar la sesión.

Para distinguir un fallo de activación de un fallo al entender la orden, esperá a que diga «Esperando» y probá «Orión» seguido de «¿Qué hora es?» cuando comience a escuchar. Si no se activa, en una terminal interactiva podés pulsar Enter mientras espera para continuar las pruebas. En modo charla no hace falta repetir «Orión». Decí «Termina el modo charla» para volver a la activación normal.

Abrí [el tablero local](http://127.0.0.1:8765/) y comprobá que aparezcan la
transcripción, la decisión y los tiempos. Si entendió otra cosa, revisá primero
la transcripción. Si el texto está bien, revisá qué herramienta eligió y qué
permiso obtuvo. Los registros contienen texto privado. Para mostrar el diseño
sin compartirlos, ejecutá `venv/bin/python scripts/demo_orion.py` y abrí
[la demo](../logs/orion/vista-previa.html).

| Para probar | Decí |
| --- | --- |
| Estado inmediato | ¿Cómo está el computador? |
| Trabajo en segundo plano | Averigua qué programas gastan más memoria y me avisas |
| Seguimiento | ¿Cómo van mis encargos? |
| Aviso con hora | Recuérdame tomar agua mañana a las nueve |
| Charla | Dame ideas para una tarde con amigos |
| Búsqueda en línea | Busca ideas para decorar la sala |

Antes de confirmar un cambio, verificá el destino en pantalla. Si la voz no
alcanza 0,90, esperá la confirmación. Las acciones destructivas requieren
pantalla incluso con voz verificada.

## Servicios opcionales

- En el celular, conectá Tailscale con la misma identidad del portátil. Con el
  agente activo, abrí [el portal HTTPS](https://tu-equipo.tu-tailnet.ts.net:8443/).
  Probá la hora por texto y después por voz dando permiso al micrófono.
  En el menú del navegador elegí añadir a inicio si aparece la opción.
  Si falla HTTPS, verificá la conexión y la vigencia del certificado.
- Panel manual de Spotify (`./venv/bin/python -m panel_spotify`, aparte del agente): escucha en
  `http://127.0.0.1:8766` (el tablero de Orión usa el 8765). En el panel de desarrolladores de Spotify
  registra como dirección de retorno exactamente `http://127.0.0.1:8766/callback`. Si usas otro puerto
  (`ORION_SPOTIFY_PUERTO`), registra también esa dirección; el panel se niega a usar el 8765.
- Para Spotify iniciá sesión en la app de escritorio y probá «abre Spotify».
  Comprobá por separado que haya sonido al pedir música. Para el televisor
  empezá con «sube el volumen de la tele» y comprobá el cambio en el Samsung.
- Para Jellyfin seguí [la guía del servidor](orion-servidor.md). El reinicio
  remoto está desactivado.
- Para correo y agenda habilitá Gmail API y Google Calendar API, guardá el
  cliente OAuth de escritorio en `~/.config/orion/google-client.json` y ejecutá
  `venv/bin/python scripts/vincular_google.py` en tu sesión. Revisá los permisos
  de lectura antes de autorizar. El llavero conserva la autorización.

## Decisiones sobre las diez preguntas del plan

1. **RAM.** Separá el proceso Python de los servidores de inferencia al sumar
   memoria. El perfil aislado alcanzó 1651 MiB. Importar el agente dejó el proceso
   en 173 MiB. Los dos detectores añadieron 170 MiB, Phonon y su caché 376 MiB
   y Nemotron 929 MiB con la primera inferencia. Priorizaría medir el coste de
   compartir detectores y reducir la caché antes de migrar código.
   Usá `venv/bin/python benchmarks/perfil_orion.py` para aislar cargas
   y `benchmarks/pila_orion.py` para medir la pila. Mantendría Qwen bajo demanda.
2. **Rust o Go.** Mantendría Python y la inferencia nativa de sherpa-onnx.
   Con 50 audios, ajustar la cola redujo el cierre mediano de 204 a 128 ms.
   Falta una comparación de implementaciones que justifique una reescritura.
3. **Roles.** Atajos y FunctionGemma para intención, Bonsai 2B para herramientas,
   Tiny Aya para charla, Qwen3.5-4B para razonamiento y trabajo diferido.
   El pico observado de 3265 MiB deja margen bajo 8 GiB en la prueba corta.
   Calificá las respuestas mezcladas del 1 al 5 antes de abrir la clave.
4. **Acciones.** Herramientas JSON con esquema, argumentos contrastados con
   la frase y autorización por turno. Evitaría ejecutar código generado.
5. **Memoria.** Mantendría SQLite FTS5. Compará los aciertos literales y por
   paráfrasis con `venv/bin/python benchmarks/memoria_es.py`. Para valorar
   MemPalace faltan su RAM, latencia y precisión en las mismas consultas.
6. **Mejora.** Revisar errores consentidos, etiquetar, separar por sesión,
   comparar candidatos fuera de producción y bloquear cualquier regresión
   de permisos. Activación manual y conservación del modelo anterior.
7. **Celular.** Usaría primero el portal privado existente. Si se incorpora
   Telegram, limitarlo a consultas de lectura con identidad autorizada,
   dejando las confirmaciones sensibles en el portátil.
8. **Voz.** Grabar positivos y negativos difíciles como «avión» y «camión»
   a distintas distancias. Reservar sesiones completas con `--evaluacion`.
   Medir falsos disparos por hora y omisiones antes de activar. Para Nemotron,
   completar los 200 audios, medir WER y revisar errores repetidos antes de
   probar vocabulario dirigido o entrenar adaptadores.
9. **Charla.** Mantendría Tiny Aya provisionalmente. Comparar naturalidad,
   fidelidad y tiempo hasta el primer audio. Probar primero instrucciones y
   enrutamiento. Solo estudiaría LoRA o destilación con ejemplos autorizados
   y evaluación separada. Compararía cuantizaciones sobre esas mismas frases.
10. **Utilidad diaria.** Probaría un resumen optativo al empezar el día con
    agenda, recordatorios y encargos pendientes. Mediría cuántas sugerencias
    se aceptan y permitiría silenciarlas.

## Cómo interpretar el 200/200

El [corpus](../benchmarks/corpus/orion.tsv) contiene 110 comandos, 45 preguntas,
30 textos con pausas y 15 casos de televisión. En 160 filas se espera una o
varias herramientas y en 40 se espera `sin_tool`. Cada fila vale un punto
si la secuencia de nombres coincide con la etiqueta esperada.

Desde la raíz, ejecutá `venv/bin/python -u benchmarks/router_orion.py --corpus`.
Por ejemplo, «cómo está el computador» debe elegir `estado_pc`, mientras que
«dame ideas para una tarde con amigos» debe quedar en `sin_tool`. El programa
normaliza espacios y el signo de pausa, prueba atajos y consulta el modelo
si hace falta. En la última corrida hizo 33 consultas al router. La opción
`--atajos` permite repetir la evaluación sin el modelo y pasó de 192/200 a 193/200 al añadir el cálculo hablado.

El evaluador termina antes de ejecutar las herramientas. Aunque valida algunas
condiciones sobre los argumentos, no comprueba su exactitud. Si elige calcular
pero cambia un número, podría sumar el punto. Ahora hay un indicador separado para los segundos de cuatro temporizadores y la expresión de una multiplicación. El 200/200 tampoco comprueba activación,
transcripción, permisos efectivos, respuesta hablada ni tiempo de espera.
El conjunto sirvió para corregir los errores, así que mide regresiones sobre
frases conocidas. Para evaluar generalización hay que etiquetar nuevas frases
antes de probarlas y mantenerlas fuera de los ajustes.

## Medición en vivo

Durante la reproducción se exige un puntaje mínimo provisional de 0,96 para interrumpir por voz. En reposo se conserva el umbral de 0,80. En este equipo Super + Alt + B inicia un turno sin palabra de activación y
Super + Alt + I interrumpe la respuesta. Anotá los intentos sin activación,
porque no quedan como turnos en el tablero. Para resumir la sesión al terminar,
pasá a `venv/bin/python benchmarks/sesion_orion.py` la ruta del log que imprimió
el arranque. Se incluyen todos los turnos desde esa hora hasta la última escritura
del log. El tiempo se mide desde el final de voz estimado hasta la primera
marca de audio. El RSS se muestrea al cerrar cada turno y puede contar memoria
compartida más de una vez.

## Grabar la palabra «Orión»

Cerrá el agente. Desde la raíz, probá primero una tanda corta de unos cuatro minutos.

```bash
venv/bin/python benchmarks/grabar_wakeword.py tanda --frase "Orión" --n 10
```

Son diez repeticiones en cada una de cinco posiciones. Al pulsar Enter tenés ocho segundos para ubicarte. Después de cada pitido decí «Orión» una vez. Si interrumpís con Ctrl+C, los clips previos se conservan. El programa agrega archivos al volver a ejecutarlo. Si omitís `--n 10`, graba 60 repeticiones por posición. Para repetir solo el bloque de tres metros, añadí `--solo 3m`.

Podés comprobar los archivos en otra terminal durante la grabación. El comando no abre el micrófono y permite detectar clips de nivel bajo. Si un archivo aparece por revisar mientras se está escribiendo, repetí la consulta al final.

```bash
venv/bin/python benchmarks/grabar_wakeword.py estado
```

Para enseñar al detector a distinguir «Orión» de palabras como «avión» y «camión», grabá también los ejemplos guiados. En la prueba de ambiente evitá decir la palabra de activación y evitá grabar conversaciones privadas.

```bash
venv/bin/python benchmarks/grabar_wakeword.py parecidas --orion
venv/bin/python benchmarks/grabar_wakeword.py ambiente --segundos 180
```

Para evaluar en otro momento, repetí las grabaciones con `--evaluacion` antes del modo, por ejemplo `venv/bin/python benchmarks/grabar_wakeword.py --evaluacion tanda --frase "Orión" --solo 3m --n 60`. Los datos de evaluación se guardan aparte. El criterio actual de `probar_orion.py` exige 60 ejemplos a tres metros con al menos 95 % de aciertos, cero disparos con palabras parecidas y ocho horas acumuladas de ambiente reservado con un máximo de 0,5 disparos por hora. La tanda corta sirve para empezar. Con `solo_orion` activo, si falta el archivo seleccionado en `wake_word_orion` o falla la carga, solo queda la activación por teclado. Reiniciá el agente después de entrenar para cargar el nuevo archivo.

## Aprendizaje y YouTube

Al oír «Estoy pensando en aprender a tocar guitarra», Orión ofrece buscar tutoriales. Respondé «sí» para abrir los resultados de YouTube en el portátil, «mejor cursos gratuitos» para una consulta web o «no gracias» para terminar. La oferta no inicia una búsqueda. La apertura del navegador y el envío al televisor pasan por los permisos habituales.

Con el televisor encendido y en la misma red, podés usar estas órdenes desde el portátil.

| Orden | Qué hace Orión |
| --- | --- |
| Abre YouTube en el televisor | Intenta abrir la aplicación del Samsung. |
| Busca en el YouTube del televisor tutoriales de guitarra | Busca desde el portátil, lee el título del primer resultado y pregunta si lo envía a la tele. |
| Pon salsa en el YouTube del televisor | Busca el primer video y solicita su reproducción en la TV. |
| Busca salsa en el YouTube del televisor y ponla | Hace la búsqueda y el envío en una sola orden. |

La búsqueda usa `yt-dlp` sin descargar el video. Al aceptar el título anunciado, se conserva su identificador exacto. El envío usa DIAL. Una respuesta HTTP satisfactoria solo confirma la recepción de la solicitud. Falta comprobar imagen y sonido en el Samsung. La lista de resultados no aparece en la pantalla del televisor.
