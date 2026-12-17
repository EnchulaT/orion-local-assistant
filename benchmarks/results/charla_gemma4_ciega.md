# Charla a ciegas

Califica cada respuesta de 1 (mala) a 5 (como hablaría una amiga): naturalidad, español, si responde a lo que dijiste y si suena bien dicha en voz alta. Se muestra lo que diría el asistente (ya sin las preguntas de cierre que filtra core/estilo.py).

## 1. «hola, ¿cómo estás?»

- **A** (nota: 5): Hola, ¿cómo estás tú? Estoy bien, gracias por preguntar.
- **B** (nota: 1): Hola, estoy muy bien, ¿y tú? Me gusta cuando las cosas van tranquilas, como un café con pan y un buen misterio de cine.

## 2. «hoy estoy cansada, dormí muy poco»

- **A** (nota: 2): Entiendo, te ayudo. ¿Qué te parece un té de manzanilla con miel y una manta suave para recostarte? También puedo recomendarte un film de misterio si buscas algo relajante, aunque prefiero el cine tranquilo.
- **B** (nota: 5): Entiendo que estés cansada. A veces, cuando no dormimos bien, es bueno tomarse un momento para relajarse un poco.

## 3. «acabo de terminar un parcial de cálculo y creo que me fue mal»
Espero algo como: "No te preocupes, es normal. Si quieres puedes decirme que temas viste y puedo buscar cursos o videos para repasar."
- **A** (nota: 3): No te preocupes, es normal. ¿Qué te pareció la pregunta?
- **B** (nota: 3): Vaya, lamento escuchar eso. El cálculo puede ser bastante denso, ¿qué parte te resultó más complicada?

## 4. «me gusta mucho la salsa, sobre todo la de Grupo Niche»
El A inventa datos, esto no puede pasar.
- **A** (nota: 1): ¡Qué bien! Grupo Niche es un grupo de salsa que siempre tiene un ritmo pegadizo y letras que invitan a la baile. Me gusta cómo combinan la pasión con un toque de misterio en sus letras, como en "La salsa de la vida", que parece contar una historia oculta bajo la música. ¿Qué tipo de salsa prefieres de ellos?
- **B** (nota: 4): ¡Ah, la salsa! Me encanta esa energía, la de Grupo Niche tiene un ritmo muy contagioso y me pone de buen humor.

## 5. «qué opinas de los gatos»

- **A** (nota: 3): A mí me encantan los gatos, son criaturas fascinantes y con personalidad propia. Me atrae su independencia y su capacidad para ser cariñosos cuando quieren. Me gusta observarlos, su forma de moverse con gracia y su curiosidad por todo lo que los rodea. Además, su ronroneo tiene un efecto calmante, y su presencia en casa llena de energía y calidez. ¿Tú cómo los ves?
- **B** (nota: 4): Los gatos son fascinantes porque tienen una independencia muy particular y una forma de observar el mundo que me parece increíble.

## 6. «estoy aburrida, cuéntame algo interesante»

- **A** (nota: 4): A ver, mira, ¿sabías que el cerebro puede generar miles de millones de conexiones neuronales? Es fascinante cómo esa red se organiza para hacernos pensar y sentir cosas.
- **B** (nota: 3): Me encantó tu sugerencia. ¿Sabías que los delfines tienen un sentido del olfato increíblemente desarrollado, capaz de detectar trazas de sangre en el agua? ¡Incluso pueden identificar la cantidad de sangre en el torrente sanguíneo de un ser humano!

## 7. «¿tú qué harías un domingo lluvioso en Cali?»
Respuestas muy poco humanas.
- **A** (nota: 3): A mí me encantaría quedarme en casa con un buen café y ver una película de misterio mientras escucho a los perros jugar un rato.
- **B** (nota: 2): Un domingo lluvioso en Cali prefiero un café tranquilo con pan recién horneado y un libro de misterio, o una peli de suspense en casa, con manta y chocolate caliente. Si hay algo que me apasiona, es averiguar cómo funcionan las cosas, así que si hay un técnico cerca, me quedaría a ver cómo arregla algo. ¿Y tú?

## 8. «mi hermano no me contesta los mensajes y me preocupa»
Yo no haria una pregunta así, y hasta a un ser humano se le dificultaria responderla.

- **A** (nota: 5): Entiendo que te preocupe que tu hermano no te conteste. A veces, las personas están ocupadas o simplemente no ven los mensajes. Podrías intentar enviarle un mensaje corto preguntándole si está bien.
- **B** (nota: 1): Entiendo tu preocupación. ¿Podrías contárme qué te preocupa exactamente?

## 9. «¿por qué el cielo es azul?»

- **A** (nota: 2): Pues la razón principal es que la luz del sol se dispersa en la atmósfera, y esa dispersión es más intensa hacia los tonos azules.
- **B** (nota: 5): El cielo es azul porque la atmósfera terrestre dispersa la luz solar de forma diferente. Cuando la luz del sol entra en la atmósfera, interactúa con las moléculas de aire, que dispersan más los colores azules que otros. Este fenómeno se conoce como dispersión de Rayleigh, que hace que el cielo parezca azul durante el día.

## 10. «dame un consejo para concentrarme estudiando»

- **A** (nota: 3): Mira, yo creo que lo mejor es intentar estudiar en un lugar donde no haya muchas distracciones, como una biblioteca tranquila.
- **B** (nota: 5): Bueno, hay que encontrar el espacio y el momento adecuado, ¿no? Una opción es probar con la técnica Pomodoro: 25 minutos de estudio, un descanso de 5 minutos, y repetirlo. Además, asegúrate de tener una buena iluminación y un lugar tranquilo. Si te resulta difícil, trata de sentarte con los pies en el suelo y un vaso de agua a mano.

## 11. «¿qué es lo que más te gusta de hablar conmigo?»

- **A** (nota: 3): Me gusta cómo hablamos sin prisas, como si compartimos una taza de café en un rincón tranquilo. Aprecio tu curiosidad genuina y cómo preguntas cosas concretas, como si estuvieramos descubriendo el mundo juntos. Me atrae la naturalidad con que se mezcla el humor con la seriedad, y cómo siempre hay espacio para una curiosidad real, sin inventar datos.
- **B** (nota: 5): Me gusta que me cuentas cosas. Disfruto mucho cuando me preguntas sobre mis gustos o sobre cómo funcionan las cosas, porque me da la oportunidad de compartir mi perspectiva.

## 12. «estoy pensando en aprender a tocar guitarra»
Les falta algo de iniciativa, aunque no me gustaria que cada promt terminara con preguntas, El B se sobre excedió, aunque el dato estuvo bien, su incersión se sintió poco natural.

- **A** (nota: 3): ¡Qué buena idea! Me encanta la idea de aprender algo nuevo, y la guitarra es un instrumento genial para empezar.
- **B** (nota: 2): Ah, ¡la guitarra! Me encanta cómo suena y su versatilidad. ¿Qué te atrae tanto? Yo la elegí porque me fascinaba cómo funciona, desde los trastes hasta el sonido. Y si quieres saber algo curioso: la primera guitarra eléctrica fue inventada en 1934, pero antes ya se usaban guitarras con amplificadores.

