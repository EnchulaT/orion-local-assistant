# Por qué Orión está hecho así

[English](DESIGN.md) · **Español**

## De dónde salió

Un día, viendo YouTube, me encontré con un video de [brenpoly](https://github.com/brenpoly) en el que usaba una Raspberry Pi para crear un asistente de IA con recursos bastante limitados. La IA siempre me ha llamado la atención, pero en un computador como el mío (gráfica integrada, poca memoria) correr un modelo que sirva para algo parecía imposible. Por eso me impresionó tanto: no solo corrió una IA en una máquina tan limitada, sino que armó un pipeline que recibe voz y responde casi al instante.

Supe que lo quería hacer también, pero no tenía el dinero para una Raspberry Pi, así que empecé a portarlo a mi computador. Fue difícil, pero logré una versión que funcionaba. Mis conocimientos eran limitados (estoy en tercer semestre de ingeniería de sistemas), así que en vez de dejar morir el proyecto, decidí usar Claude para mejorarlo. Al principio con el plan gratis, conectado a mi computador por SSH a través de un servidor MCP; los límites se acababan rápido y avanzaba poco por semana. De pronto me encontraba viendo repos de GitHub y videos sobre modelos pequeños y pipelines parecidos al mío para ver cómo mejorarlo.

## Para qué lo quiero

Soy muy despistado. El calendario no me sirve: se me olvida poner los recordatorios, y aunque los ponga, nada asegura que la notificación me anime a hacer lo que tengo que hacer. Que Orión me diga en voz alta lo que a mí se me olvida, cuando estoy frente al computador, es un salvavidas.

Después vino lo demás: que me ayude a revisar problemas en mi servidor, que prenda la tele, que ponga música, como una Alexa o un Gemini. Y lo más increíble es que corre en mi casa: nadie me lo puede quitar, restringir ni poner detrás de un pago. No le pago a nadie y no le vendo mis datos a nadie. Gemini es un gran asistente en la nube, pero no hay nada como tener algo que sea tuyo.

Lo hago por personas como yo: gente que quiere correr IA en el equipo que tiene, que quiere su propio Jarvis, que sirva para algo y no sea solo decoración, sin entregar sus datos a compañías multimillonarias. Por eso también es personalizable: la idea es que cada quien pueda armar su propio Orión para lo que necesite.

## El presupuesto: 8 GB de RAM y sin GPU

Mi portátil tiene 24 GB de RAM. Si el asistente usa como máximo 8 GB, me queda suficiente para usar el resto del sistema con normalidad. Además, entre más pequeño sea el asistente, más personas podrán usarlo: hoy la mayoría de portátiles vienen con 16 GB, así que alcanzaría. Hoy todo el sistema llega a un pico de 2,9 GiB ([medición](../benchmarks/results/extremo_a_extremo.md)).

## Lo que quité, y por qué

- **El personaje de BMO.** Lo quería conservar. Pasé semanas intentando entrenar una voz que se pareciera a la de BMO y diseñando una interfaz, y los resultados no me gustaron. Ya no tenía ganas de nada, así que preferí desechar todo y diseñar algo yo mismo, que curiosamente también refleja mejor la intención del proyecto.
- **La visión con cámara.** La cámara de mi portátil es muy mala: no la puedo usar ni probar todavía. No vale la pena mantener algo que no puedo usar para nada.
- **Ollama.** Después de varios benchmarks, llama.cpp con Vulkan resultó ser la forma más rápida de correr estos modelos en mi portátil ([CPU](../benchmarks/results/llm_cpu.md), [Vulkan](../benchmarks/results/llm_vulkan.md)).
- **Los modelos de audio a audio.** Primero pensé en algo tipo Gemini Live: un modelo que reciba audio y responda con audio, sin transcribir. Sin GPU me di cuenta de que era imposible y cambié el enfoque a un pipeline: voz a texto, LLM y texto a voz.

## Por qué tres modelos y no uno

Empecé con **Granite 4.1 3B** (IBM). En mis benchmarks era el mejor eligiendo herramientas, era rápido y respondía bastante bien. Probé muchísimos modelos: los Qwen fueron los más decepcionantes en tool calling y súper lentos, y los de Google también. Granite salió de la nada y fue casi perfecto; su único fallo era disparar la búsqueda web cuando le preguntabas la capital de Francia, que ni siquiera está tan mal.

Pero para conversar, o para cosas serias como consultar el estado de mi sistema o escribir código, se quedaba corto. Así que agregué un **trabajador**: un modelo más fuerte que se despierta solo cuando hace falta.

Mientras entrenaba la palabra de despertar descubrí los **routers**: modelos pequeños que se encargan solo de decidir qué herramienta usar. Así puedo usar otro modelo, sin tools, para **charlar**, y bajan mucho los errores de herramientas. Si los modelos nuevos que estoy probando no funcionan, tal vez vuelva a Granite.

## Por qué atajos antes que el LLM

Los modelos de 1 a 3B eligen mal las herramientas. Las órdenes comunes («abre Spotify», «pon un timer») las atrapa primero una regla determinística, que responde en milisegundos y no se equivoca; solo lo que no encaja pasa al router.

## Cómo trabajo

1. **Investigo:** busco inspiración en repos, videos de YouTube y redes sociales. También ayuda salir a caminar un rato.
2. **Elijo qué mejorar:** un modelo nuevo, la cabeza de la palabra de despertar, el pipeline, el manejo del contexto, el motor de inferencia…
3. **Hago un plan con Claude:** limitamos exactamente qué se va a cambiar y qué pruebas concretas dan la tarea por terminada.
4. **Mido:** benchmarks y pruebas reales con mi voz y mi casa.
5. **Decido yo:** analizo los resultados y las salidas de cada modelo, pruebo el producto y le doy feedback al agente: qué no funciona, qué no me gusta y por qué. Luego planteamos cómo corregirlo, y así hasta tener un avance.

Claude no propone muchas cosas, y a veces hace las cosas mal o no como a mí me gusta. Muchas veces he tenido que corregir cómo resuelve un problema o cómo lo enfoca antes de que cometa un error más grave. Es una muy buena herramienta, pero requiere algo de conocimiento para usarla a todo su potencial.
