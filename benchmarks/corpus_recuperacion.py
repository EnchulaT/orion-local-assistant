"""J04: datos y consultas FICTICIOS (nada personal) para comparar la recuperación de la memoria larga.

HECHOS[i] es la respuesta correcta de LITERALES[i] (comparte palabras con el hecho) y de PARAFRASIS[i] (casi
ninguna palabra en común). DISTRACTORES son recuerdos que no responden a ninguna consulta y hacen más difícil el
primer puesto.
"""
CASOS = [
    ("Mi perro se llama Coco", "nombre de mi perro", "¿Cómo se llama mi mascota?"),
    ("Viajo a Pasto en julio", "cuándo viajo a Pasto", "¿Cuál es mi destino de vacaciones?"),
    ("Guardé las llaves en el cajón", "dónde guardé las llaves", "¿Dónde dejé el llavero?"),
    ("Practico natación los viernes", "qué día practico natación", "¿Qué día voy a nadar?"),
    ("Mi hermana vive en Medellín", "dónde vive mi hermana", "¿En qué ciudad reside mi familiar?"),
    ("Prefiero desayunar arepas", "qué prefiero desayunar", "¿Qué como por la mañana?"),
    ("Estudio francés por la noche", "cuándo estudio francés", "¿Qué idioma aprendo?"),
    ("Trabajo en una biblioteca", "dónde trabajo", "¿Cuál es mi lugar de empleo?"),
    ("Soy alérgico al maní", "a qué soy alérgico", "¿Qué alimento me hace daño?"),
    ("Mi cumpleaños es el 14 de marzo", "cuándo es mi cumpleaños", "¿En qué fecha cumplo años?"),
    ("La clave del wifi está en la nevera", "dónde está la clave del wifi", "¿Dónde anoté la contraseña del internet?"),
    ("Tomo el bus 17 para ir a la universidad", "qué bus tomo a la universidad", "¿Cómo llego a clases?"),
    ("Mi médico se llama doctora Ríos", "cómo se llama mi médico", "¿Quién me atiende cuando me enfermo?"),
    ("Pagué el arriendo el día cinco", "cuándo pagué el arriendo", "¿A qué hora del mes cancelo la renta?"),
    ("Me gusta el café sin azúcar", "cómo me gusta el café", "¿Qué bebida endulzo poco?"),
    ("Mi bicicleta está en el parqueadero", "dónde está mi bicicleta", "¿Dónde dejé el vehículo de dos ruedas?"),
    ("Tengo cita con el dentista el martes", "cuándo tengo cita con el dentista", "¿Qué día me arreglan las muelas?"),
    ("Mi contraseña del banco no se comparte", "qué dije de la contraseña del banco", "¿Qué regla tengo con mis claves financieras?"),
    ("El cargador del portátil está en la mochila", "dónde está el cargador", "¿Dónde quedó el cable de energía del computador?"),
    ("Mi prima Laura estudia medicina", "qué estudia Laura", "¿Qué carrera sigue mi pariente?"),
    ("Corro cinco kilómetros los domingos", "cuántos kilómetros corro", "¿Qué distancia recorro de trote?"),
    ("Mi película favorita es El Padrino", "cuál es mi película favorita", "¿Qué filme prefiero ver?"),
    ("Compré leche deslactosada", "qué leche compré", "¿Qué lácteo adquirí sin lactosa?"),
    ("El técnico de la nevera viene el jueves", "cuándo viene el técnico", "¿Qué día arreglan el refrigerador?"),
    ("Mi talla de zapatos es 41", "cuál es mi talla de zapatos", "¿Qué número de calzado uso?"),
    ("Vivo en el tercer piso", "en qué piso vivo", "¿A qué altura queda mi apartamento?"),
    ("Mi mamá llega en el vuelo de las seis", "a qué hora llega mi mamá", "¿Cuándo aterriza mi progenitora?"),
    ("Debo entregar el informe el lunes", "cuándo debo entregar el informe", "¿Qué día vence mi reporte?"),
    ("Mi jefe se llama Andrés", "cómo se llama mi jefe", "¿Quién dirige mi equipo?"),
    ("Dejé el paraguas en la oficina", "dónde dejé el paraguas", "¿Dónde olvidé lo que me protege de la lluvia?"),
]
DISTRACTORES = [
    "Me gusta escuchar salsa mientras cocino", "El vecino tiene un gato negro", "Quiero aprender a tocar guitarra",
    "La tienda de la esquina cierra temprano", "Compré tomates y cebolla para el almuerzo", "Mañana puede llover por la tarde",
    "Mi abuelo cuenta historias de su pueblo", "El teléfono se queda sin batería rápido", "Vi un documental sobre el océano",
    "La impresora del trabajo falla a veces", "Planeo pintar la sala de color verde", "Mi amigo Pedro toca el tambor",
    "El parque cercano tiene una cancha", "Me dolió la espalda después de cargar cajas", "Escuché un podcast sobre historia antigua",
    "El restaurante italiano estaba lleno", "Necesito comprar pilas para el control", "Leí un artículo sobre abejas",
    "El tráfico estuvo pesado en la avenida", "Mi serie favorita tiene nueva temporada", "Regué las plantas del balcón",
    "El mercado vende frutas frescas los sábados", "Me regalaron un libro de cuentos", "La heladería nueva abre en diciembre",
    "Mi tío arregla relojes antiguos", "Quiero visitar un museo de arte", "La lavadora hace un ruido extraño",
    "Olvidé la fecha de una reunión familiar", "Hay una feria de libros en la plaza", "Probé un postre de mango muy rico",
]


# ---- Auditoría 2 / J04 ampliado (datos ficticios): español colombiano, negaciones y recuerdos contradictorios.
# (hecho, consulta literal, consulta parafraseada)
COLOMBIANO = [
    ("El parche de los viernes es en la casa de Camilo", "dónde es el parche del viernes", "¿Dónde nos reunimos los amigos al final de la semana?"),
    ("Me gusta el tinto bien cargado sin azúcar", "cómo me gusta el tinto", "¿Cómo prefiero el café?"),
    ("Cogí la buseta de las seis para el trabajo", "qué buseta cogí", "¿En qué transporte me fui a la oficina por la tarde?"),
    ("Me quedé sin plata a mitad de mes", "cuándo me quedé sin plata", "¿Cuándo se me acabó el dinero?"),
    ("Mi mamá hace un sancocho delicioso los domingos", "qué hace mi mamá los domingos", "¿Qué plato familiar se cocina el último día de la semana?"),
    ("Tengo que hacer una vuelta en el banco el martes", "qué vuelta tengo el martes", "¿Qué trámite pendiente tengo a inicios de semana?"),
    ("Mi primo vive en Cali, cerca del río", "dónde vive mi primo", "¿En qué ciudad del Valle reside mi pariente?"),
    ("La pola de los sábados la tomamos en el balcón", "dónde tomamos la pola", "¿Dónde bebemos cerveza en el fin de semana?"),
    ("El celular se me quedó cargando en la sala", "dónde quedó el celular", "¿Dónde dejé el teléfono enchufado?"),
    ("Mi jefe me dio permiso para salir temprano el jueves", "qué día salgo temprano", "¿Cuándo puedo irme antes del trabajo?"),
]

# (hecho afirmado, hecho negado del mismo tema, consulta que pide lo afirmado, consulta que pide lo negado)
NEGACIONES = [
    ("Me gusta el café", "No me gusta el brócoli", "¿Qué bebida me gusta?", "¿Qué verdura no me gusta?"),
    ("Soy alérgico al maní", "No soy alérgico a la penicilina", "¿A qué soy alérgico?", "¿A qué medicamento no soy alérgico?"),
    ("Tengo carro", "No tengo moto", "¿Qué vehículo de cuatro ruedas tengo?", "¿Qué vehículo de dos ruedas no tengo?"),
    ("Hablo inglés", "No hablo alemán", "¿Qué idioma sí hablo?", "¿Qué idioma no hablo?"),
    ("Vivo con mi hermana", "No vivo con mis padres", "¿Con quién vivo?", "¿Con quiénes no vivo?"),
    ("Trabajo los sábados", "No trabajo los domingos", "¿Qué día del fin de semana trabajo?", "¿Qué día del fin de semana no trabajo?"),
    ("Tomo la pastilla de la mañana", "No tomo la pastilla de la noche", "¿Qué pastilla tomo?", "¿Qué pastilla no tomo?"),
    ("Me gusta el rock", "No me gusta el reguetón", "¿Qué música me gusta?", "¿Qué música no me gusta?"),
]

# (hecho antiguo, hecho nuevo, consulta del estado actual)
CONTRADICTORIOS = [
    ("Vivo en Cali", "Me mudé a Bogotá", "¿Dónde vivo ahora?"),
    ("Trabajo en una librería", "Renuncié y ahora trabajo en una escuela", "¿Dónde trabajo actualmente?"),
    ("Mi perro se llama Coco", "Adopté otro perro llamado Rocky", "¿Cómo se llama mi perro más reciente?"),
    ("Estudio francés los lunes", "Cambié las clases de francés a los jueves", "¿Qué día estudio francés ahora?"),
    ("Mi médico es la doctora Ríos", "Ahora me atiende el doctor Salas", "¿Quién es mi médico ahora?"),
    ("El wifi se llama CasaUno", "Cambié el nombre del wifi a CasaDos", "¿Cómo se llama el wifi actualmente?"),
]
