# Orión · Punto de reanudación

Guardado el 15 de diciembre de 2026. El alcance parte del [plan de Orión](../orion-plan-para-gpt-astra.md) y cubre las fases compatibles con funcionamiento local.

## Podés probar ahora

- Abrí [la demo interactiva](../logs/orion/vista-previa.html) para ver el tablero, el portal del celular y el círculo de escritorio con ejemplos ficticios. Si falta el archivo, regeneralo desde el repositorio con `venv/bin/python scripts/demo_orion.py`.
- Con Orión corriendo, el tablero real está en `http://127.0.0.1:8765/`. Ahí aparecen transcripciones, tiempos, decisiones de permisos, memoria de procesos y trabajos recientes.
- El portal de prueba del celular se verificó en Chrome con HTTPS usando el certificado real del portátil y respuestas ficticias. Con Orión corriendo y Tailscale conectado en ambos dispositivos, la dirección es `https://tu-equipo.tu-tailnet.ts.net:8443/`. Falta probarlo desde el celular. Se emitió el certificado autorizado y vence el 14 de marzo de 2027.
- La [guía de SSH](orion-servidor.md) explica cómo crear una clave y una cuenta dedicada. La consulta de solo lectura con `usuario@192.168.1.10` confirmó Jellyfin activo en systemd. La parte de Docker no se completó. Los scripts para la cuenta dedicada quedaron en el repositorio, pendientes de instalación por el usuario. El reinicio remoto está desactivado.

## Decisiones de la sesión

- El núcleo debe funcionar sin internet. Cuando haya conexión, puede usar búsquedas e investigación, Gmail, Google Calendar y reproducción en línea.
- Las acciones con cambios requieren voz verificada o confirmación en pantalla. Las acciones destructivas y el reinicio de Jellyfin requieren pantalla. El umbral inicial de verificación es 0,90, por lo que cabe esperar confirmaciones frecuentes.
- El tablero puede guardar tiempos, texto y acciones. Los turnos y disparos de voz no generan nuevos archivos de audio. Las grabaciones manuales para calibrar o medir requieren una sesión deliberada.
- La configuración local selecciona solo «Orión». Si falta el candidato, queda la activación por teclado. Spotify se usa con la app de escritorio y una cuenta gratuita.

## Cambios preparados

- Nemotron 560 ms en español, cierre de 0,64 s y sin respaldo Whisper. Bitácora por turno y tablero de lectura local.
- Cola persistente en SQLite para encargos y memoria. Qwen3.5-4B se carga bajo demanda, con prioridad reducida y margen de memoria. Los recordatorios con hora resoluble se guardan en el turno con la fecha calculada por código.
- Atajos, protección para menciones y negaciones, ejecución de varias órdenes y confirmaciones. Agregados YouTube, Spotify de escritorio, consultas de Jellyfin y arr-stack, y conectores de lectura de Google.
- Portal HTTPS de Tailscale restringido a pares de la misma identidad, texto y audio en memoria. Nueva vista gráfica de escritorio.
- Corpus fijo de 200 textos etiquetados. Ya hay audio para 50. Los guiones para grabar incluyen una colección reservada para evaluar la palabra de activación. El candidato se guarda aparte y se activa eligiendo explícitamente su ruta en `wake_word_orion`.

## Resultados de esta sesión

| Medición | Resultado |
| --- | --- |
| Portátil | ASUS Vivobook X1605ZA, i5-12500H, Iris Xe, unos 23 GiB visibles en Arch |
| Nemotron en 50 audios | WER 8,60 %. Cierre p50 128 ms con cola de 0,64 s frente a 204 ms con 0,80 s, con las mismas transcripciones normalizadas |
| RAM de procesos | 2.191 MiB con audio, Bonsai 2B y FunctionGemma, 2.802 MiB con Tiny Aya también cargado, 3.265 MiB de pico durante prueba con Qwen4B. Falta medir sesión larga con la interfaz real |
| Historial, fin de habla a primer audio | p50 de 2,26 s en atajos, 1,26 s por router, 3,12 s por LLM. Las metas de 1,2 s y 2 s siguen pendientes |
| Corpus de intenciones, sin ejecutar acciones | 193/200 con atajos, 200/200 con atajos y router (antes 190 y 193) |
| Pruebas automáticas | 700 aprobadas con sockets locales, dos advertencias. Ambos scripts de servidor pasaron sh -n |

## Continuación del 14 de diciembre

- [Guía de uso y respuestas al plan](orion-uso.md). Perfil aislado de audio con OMP_NUM_THREADS=2 y OPENBLAS_NUM_THREADS=1, 1651 MiB tras verificar la voz.
- Corregidas las siete derivaciones y la separación de «y luego me cuentas». La prueba en seco con `venv/bin/python -u benchmarks/router_orion.py --corpus` usó el router 33 veces tras la corrección de cálculo y verificó 5/5 argumentos de temporizadores y cálculo. Con `--reserva` acertó 10/10. Son variantes de regresión, una sirvió para ajustar la separación. Falta validar con frases independientes.
- [Charla ciega](../logs/orion/charla-14/charla_ciega.md) con el prompt general, 12 frases por modelo. Se detectó que difería de PROMPT_CHARLA y se corrigió el script. Falta la calificación personal. Hubo respuestas truncadas y carga simultánea, descartar los tiempos para elegir modelo.
- `venv/bin/python benchmarks/memoria_es.py` con datos ficticios. SQLite FTS5 acertó 8/8 literales y 2/8 paráfrasis (0,25 ms por consulta). Tiny Aya con promedio de vectores acertó 7/8 y 3/8 (4,97 s por lote de 24 textos incluida la carga). Se limitó el contexto a 512 tras observar presión de RAM con el valor por defecto. Sigue SQLite. Falta comparar un modelo especializado y MemPalace.

## Prueba real de escritorio del 14 de diciembre

- Primer arranque a las 23:12:13. En 13 turnos hubo 5 completos, 4 interrumpidos, 3 sin voz y un error de cálculo. Máximo RSS observado al cierre de turnos de 3938 MiB, incluida la ventana. Mediana hasta la primera escritura de audio de 634 ms en 3 atajos sin búsqueda, 2292 ms en 3 turnos de charla por LLM y 12364,5 ms en dos consultas web. La muestra incluye respuestas interrumpidas después del primer audio.
- Dos interrupciones involuntarias confirmadas durante el estado del equipo y las noticias. Se ensaya un mínimo de 0,96 para interrumpir mientras habla, sin cambiar 0,80 en reposo. Se registra el detector y puntaje de la interrupción sin guardar audio. El candidato de Orión queda desactivado por defecto al quitar una clave duplicada.
- El caso 125 obtuvo el punto por elegir la calculadora aunque la expresión llegó incompleta. Ahora se extraen los dos operandos en español y se mide aparte la exactitud de argumentos de cinco casos. Ver [interpretación y medición](orion-uso.md#cómo-interpretar-el-200200).

- Segundo arranque a las 23:17:33. Siete respuestas sin interrupción y una activación sin voz. La misma multiplicación produjo `45*12` y CALC_RESULT en vivo con 1439 ms al primer audio. RSS máximo al finalizar turnos de 4133 MiB. «Completo» solo indica que acabó el turno. Una suma de miles se derivó a charla y una consulta sobre RAM del asistente al buscador web. Se añadieron atajos y pruebas para ambos casos.
- Phonon recibe los enteros aislados de dos a nueve cifras escritos con palabras en español. La regla conserva ceros iniciales, horas y decimales. El detector de final de turno reconoce «45x» como operación incompleta.

- Tercer arranque a las 23:22:05. Diez turnos completos, una orden de TV denegada al cerrar y ninguna interrupción por activación. La suma 82000 + 25000, la resta 82000 − 25000 y el producto 9 × 80 pasaron por la calculadora en vivo (712, 560 y 576 ms hasta el audio). El consumo de RAM propio se consultó localmente en 657 ms. Se interpreta «Google» como Chrome en consultas de uso de RAM. Las preguntas por raíces y cuadrados fueron a charla en vivo. Tras ajustar el código, se reprodujeron las ocho transcripciones matemáticas con la calculadora local y los resultados fueron correctos. Falta oír las raíces y potencias tras reiniciar.
- En las tres rondas se registraron 32 turnos. El máximo observado de RSS al cierre fue 4133 MiB. El contador de turnos incluye activaciones sin voz y excluye llamadas que no superaron el umbral. Son sesiones cortas con reinicios. La precisión de activación necesita pruebas intencionales de interrupción con el nuevo umbral.

## Comparación de conversación con PROMPT_CHARLA

[Evaluación a ciegas](../logs/orion/comparativa/charla.md) con 12 frases y cuatro modelos en CPU. Las letras cambian por frase. [Clave local](../logs/orion/comparativa/clave.json). Se hicieron dos tandas secuenciales sin el agente activo. Mediana al primer token y velocidad media según los [resultados de los modelos actuales](../logs/orion/charla-voz/charla.md) y los [dos de 4B](../logs/orion/charla-4b/charla.md).

| Modelo | Primer token | Tokens/s |
| --- | ---: | ---: |
| Tiny Aya | 0,73 s | 9,0 |
| Bonsai 4B | 1,21 s | 10,9 |
| Qwen3.5 4B | 1,39 s | 6,0 |
| Bonsai 2B | 1,85 s | 17,2 |

Ninguna generación alcanzó el límite de tokens. Una de las 48 respuestas quedó vacía tras el filtro de estilo en la simulación. Falta evaluar calidad personal y diálogo con historial. Se conserva Tiny Aya. Las cifras de un solo pase con carga variable del sistema son orientativas.

## Preferencias de conversación, TV y activación

- Votación por orden de frase de [la prueba anterior](../logs/orion/comparativa/charla.md) con letras B, C, D, A, D, C, D, ninguna, A, A, C, ninguna. Se interpreta el segundo 11 como el 12 por la referencia a la guitarra. Qwen3.5 4B obtuvo cuatro votos. Tiny Aya, Bonsai 2B y Bonsai 4B recibieron dos cada uno. No se evaluó Qwen 2B en esa prueba.
- Se ajustó PROMPT_CHARLA para evitar apelativos y responder con calidez y consejos concretos. En el portátil, «Estoy pensando en aprender a tocar guitarra» ofrece buscar tutoriales. Se puede aceptar, declinar o pedir cursos gratuitos. El seguimiento usa una pregunta temporal, sin ejecutar una búsqueda al ofrecerla.
- En YouTube del televisor, «busca» permite escuchar el primer título y aceptar ese video. «Pon» pide reproducir directamente. Se comprobó una búsqueda real de tutoriales y se simuló el envío al Samsung. La consulta de estado no confirmó que estuviera encendido. Falta comprobar la reproducción física. La búsqueda se hace en el portátil.
- Empezaron las grabaciones de «Orión». `venv/bin/python benchmarks/grabar_wakeword.py estado` comprueba los archivos de las tandas sin abrir el micrófono. Ver [los comandos y las pruebas reservadas](orion-uso.md#grabar-la-palabra-orión).

- Descargado [Qwen3.5 2B Q4_K_M de Unsloth](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/f6d5376be1edb4d416d56da11e5397a961aca8ae/Qwen3.5-2B-Q4_K_M.gguf) a `models/llm/Qwen3.5-2B-Q4_K_M.gguf`. SHA-256 verificado. En 12 frases con el tono nuevo, [Qwen 2B](../logs/orion/tono-qwen2/charla.md) dio 0,33 s de mediana al primer token y 18,8 tokens/s frente a 0,80 s y 8,3 tokens/s en [Tiny Aya](../logs/orion/tono-aya/charla.md). Pruebas por separado, con descarga en curso durante Tiny Aya. Las dos series evalúan el modelo aislado, sin historial ni audio. Se mantiene Tiny Aya por defecto pendiente de la [comparación de tono a ciegas](../logs/orion/comparativa-tono/charla.md). La respuesta de guitarra en el portátil va por la oferta directa.
- Tras estos cambios, 700 pruebas aprobadas, corpus 200/200, argumentos 5/5 y variantes 10/10. Las consultas a YouTube funcionan con el buscador real. El envío del identificador se probó con respuestas simuladas.

## 15 de diciembre · Activación y órdenes de TV

- La sesión remota iniciada a las 00:18 duró unos 19 minutos. Hubo 34 turnos completos, uno cancelado y dos errores de encendido en 37 turnos. RSS inicial de 3178 MiB, máximo de 3864 y final de 3808. No hay tiempos de primer audio en estos turnos.
- El router podía interpretar «Intenta pagar el televisor otra vez a ver» como encendido. Ahora se comprueba el verbo en el atajo y al validar propuestas. «Cuando digo prende la tele» cuenta como mención. Se conserva el atajo histórico «Paga el televisor» para apagar. Los permisos siguen vigentes. El envío de encendido se simuló con tres casos, incluida la falta de respuesta. Falta la prueba física.
- Se ampliaron las variantes de texto de 10 a 25. La primera medición con el router dio 24/25. Tras corregir la mención, 25/25, corpus 200/200 y argumentos 5/5. Esos ejemplos ya se usaron para ajustar el código.
- Hay 100 WAV de «Orión» en cinco posiciones. Se inició el [entrenamiento local](../logs/orion/entrenar-20261215.log) con `--palabra orion --cv-despues`. Este modo guarda el candidato antes de validar en serie para reducir el uso de RAM. La tarea de usuario se llama `orion-entrenar-20261215.service`. No duplicarla mientras siga activa.
- El evaluador prepara dos segundos de contexto silencioso para que la espera inicial de 1,28 s no oculte la voz al comienzo de cada archivo. El silencio queda fuera del tiempo medido. No hay positivos reservados todavía.

- Se excluyen de los negativos del corpus las frases que contienen la palabra entrenada, con o sin tilde. Afectará a las grabaciones 051, 139, 186 y 191 cuando se incorporen. Las 50 actuales no dicen «Orión». La suite completa dio 719 pruebas aprobadas.

### Candidato disponible a las 07:05

- Se guardó `models/wakeword_orion_candidato.npz` con 100 positivos, 924 negativos y 376 tramos de ambiente. Se comprobó la carga local con umbral 0,90 y tres fragmentos. La [validación cruzada](../logs/orion/wakeword-orion-cv.md) quedó ejecutándose de forma independiente, en el primero de cinco pliegues al cerrar esta nota.
- Reproducción de entrenamiento con detector y filtro de pico reales. Tras silencio digital se detectaron 65/100 positivos, 17/20 a tres metros. Cero disparos en 100 palabras parecidas y 95 falsas activaciones históricas. Al preparar el detector con los dos segundos de ambiente usados para entrenar, se detectaron 99/100 positivos. Esta diferencia indica sensibilidad al contexto anterior. Ninguna de esas cifras estima el acierto en sesiones nuevas. Se conserva el umbral entrenado.
- Para la prueba física, iniciar con `bash start_agent.sh`, comprobar «Orión activo», decir «Orión», esperar la escucha y pedir «Enciende el televisor». La prueba de carga se hizo sin abrir el micrófono ni controlar el televisor.

## Conversación con historial fijo

Se añadieron seis seguimientos ficticios a `benchmarks/benchmark_charla.py --historial`. Cada modelo recibió el mismo intercambio previo. Los resultados con las instrucciones actuales están en [Tiny Aya y Qwen 2B](../logs/orion/historial-20261215/charla_ciega.md) y [Qwen 4B](../logs/orion/historial-4b-20261215/charla.md). Ambos modelos pequeños fallaron al repartir diez minutos. Qwen 4B sí repartió el tiempo, pero olvidó el nombre de la gata.

Con `--prompt benchmarks/corpus/charla_contexto.txt`, [Qwen 4B](../logs/orion/historial-breve-4b-20261215/charla.md) respetó las condiciones principales en las seis respuestas. Mediana al primer token de 2,30 s. En la [otra tanda](../logs/orion/historial-breve-20261215/charla_ciega.md), Tiny Aya ignoró la corrección del martes al jueves y Qwen 2B sugirió salir de casa. Los ensayos se hicieron durante el entrenamiento. La carga varió y se midió solo texto. Se mantiene Tiny Aya a falta de probar voz y latencia en condiciones similares.

## 15 de diciembre · Ajuste tras la primera prueba real

- El Samsung AU8000 anunció otra IP por AirPlay y su API confirmó la conexión inalámbrica. Se actualizaron IP y MAC en la configuración privada. Orión confirmó el estado encendido y leyó el volumen 0. Falta probar el encendido desde reposo por Wi‑Fi.
- La sesión de las 07:18 registró ocho activaciones con el umbral del modelo de 0,90. El registro no permite contar intentos perdidos. Se probó el mismo modelo con ocho umbrales, de 0,90 a 0,50. Con silencio previo se pasó de 65/100 a 88/100 al usar 0,65. A tres metros se pasó de 17/20 a 20/20. Hubo un disparo en 100 palabras parecidas y otro en 95 falsas activaciones históricas. Con «Oriel» se pasó de 0/340 a 26/340. Son datos de entrenamiento.
- Se dejó `wake_word_orion_threshold` en 0,65 en la configuración privada. Requiere reiniciar. Durante el habla se conserva 0,96 y alcanzar el umbral inferior ya no reinicia el detector prematuramente. La validación cruzada previa seguía en el cuarto pliegue. Pasaron 722 pruebas.
- Si la prueba en vivo sigue dando omisiones, comparar un candidato separado con `venv/bin/python benchmarks/entrenar_wakeword.py --palabra orion --solo-ambiente --cv-despues --salida models/wakeword_orion_ambiente.npz --informe logs/orion/cv-ambiente.md`. No se ha iniciado ese segundo entrenamiento. El modo excluye otras palabras, corpus, falsas activaciones y palabras parecidas. Comparar también los falsos disparos antes de cambiar de modelo.

## 15 de diciembre · Prueba de las 07:34 y detector sin pitido

La sesión de las 07:34 registró 31 turnos y 17 activaciones de voz. Hubo 22 turnos completos y seis ignorados en modo charla, donde se escucha sin palabra de activación. El log no permite contar cuántas veces se dijo Orión sin respuesta. Hubo un error de reproducción de YouTube. La consulta de espacio en disco derivó a investigación web. Ahora se resuelve localmente. Ante «sí, sí, sí, por lo…» después de una búsqueda en el televisor, Orión pide aclaración una vez.

- En 86 de 100 WAV predominó el tono de 880 Hz durante los primeros 50 ms. Sin los primeros 200 ms, 18 clips tenían pico inferior a 0,05, incluidos 14 de los 20 en voz baja. La grabación futura espera 200 ms después del pitido. Los WAV originales se conservaron.
- Entrenados dos modelos separados con 100 positivos y 376 tramos de ambiente, sin otras palabras ni corpus como negativos. Se seleccionó en la configuración local `models/wakeword_orion_sin_pitido.npz`, entrenado con `--solo-ambiente --sin-pitido --sin-cv`. El [informe de validación cruzada anterior](../logs/orion/wakeword-orion-cv.md) corresponde al modelo inicial. El [otro entrenamiento](../logs/orion/entrenar-ambiente-20261215.log) mantiene el pitido y su validación corre aparte.
- Ajuste de prueba con umbral 0,85, cuatro fragmentos de 80 ms y pico mínimo 0,024. Durante el habla se conserva 0,96. Al volver al reposo, los 1,28 s de preparación proceden del anillo de audio en memoria. Sus picos no habilitan el disparo.
- [Simulación con bloques de 512 muestras](../logs/orion/validar-sin-pitido.log) usando los positivos de entrenamiento sin el aviso inicial y fragmentos de fondo. Aciertos por posición de 19/20 a 50 cm, 18/20 a 1,5 m, 20/20 a 3 m, 18/20 lejos y 18/20 en voz baja. Hubo disparos en 4/50 frases, 13/100 palabras parecidas y 8/95 falsos históricos. El candidato sigue en prueba. No hay estimación independiente de aciertos ni de falsas activaciones por hora para este modelo.
- Para volver al modelo previo, quitar las claves locales `wake_word_orion`, `wake_word_frames` y `wake_word_pico_min`, y restaurar `wake_word_orion_threshold` a 0,65. Reiniciar para aplicar cualquier cambio.

## Al retomar

1. Medir una sesión larga sin reinicios y probar interrupciones deliberadas mientras habla. Revisar la conversación con las nuevas instrucciones de tono.
2. Validar intenciones con nuevas frases independientes y preservar las barreras de permisos. Probar celular, Spotify y Samsung Tizen en los dispositivos reales.
3. Reservar grabaciones nuevas con `--evaluacion` y evaluar con `benchmarks/probar_orion.py` según la [guía de grabación](orion-uso.md#grabar-la-palabra-orión). Completar los 150 audios del corpus y volver a medir WER antes de valorar ajustes de vocabulario o adapters.
4. Gmail y Calendar requieren habilitar ambas APIs, guardar un cliente OAuth de escritorio en `~/.config/orion/google-client.json` y ejecutar `venv/bin/python scripts/vincular_google.py` desde la sesión del usuario. La autorización queda en el llavero. Las consultas están probadas con datos simulados.

El árbol ya tenía cambios locales antes de empezar. Conservá los archivos existentes y la configuración privada. Las claves TLS, informes locales, conjuntos de audio y demo generada están fuera de Git.
