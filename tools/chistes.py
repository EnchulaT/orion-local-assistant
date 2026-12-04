"""Chistes de verdad: un modelo de 3B los inventaba (y salían malos). Colección curada, en español,
de los que funcionan dichos en voz alta. No se repite ninguno hasta haber contado todos.

Para agregar los tuyos: una línea más en CHISTES (pregunta y remate, separados por « — »: BMO hace
una pausa entre los dos)."""
import random

from tools.decorator import tool

CHISTES = [
    "¿Qué le dice una iguana a su hermana gemela? — Somos iguanitas.",
    "¿Cuál es el café más peligroso del mundo? — El ex-preso.",
    "¿Qué hace una abeja en el gimnasio? — ¡Zum-ba!",
    "¿Por qué el libro de matemáticas está triste? — Porque tiene muchos problemas.",
    "¿Qué le dijo un techo a otro techo? — Techo de menos.",
    "¿Cómo se despiden los químicos? — Ácido un placer.",
    "¿Qué le dice el número 1 al número 10? — Para ser como yo, tienes que ser sincero.",
    "¿Por qué los pájaros no usan Facebook? — Porque ya tienen Twitter.",
    "¿Qué le dice una impresora a otra? — ¿Esa hoja es tuya o es impresión mía?",
    "¿Cuál es el colmo de un electricista? — Que su mujer se llame Luz y sus hijos le sigan la corriente.",
    "¿Qué hace un perro con un taladro? — Taladrando.",
    "¿Cuál es el colmo de un jardinero? — Que su novia lo deje plantado.",
    "¿Qué le dijo el pez a otro pez? — Nada.",
    "¿Cómo se dice pañuelo en japonés? — Saka-moko.",
    "¿Qué le dice un gusano a otro gusano? — Voy a dar una vuelta a la manzana.",
    "¿Por qué la escoba está feliz? — Porque ve-barrer.",
    "¿Qué le dijo el semáforo al carro? — No me mires, que me estoy cambiando.",
    "¿Cuál es el animal más antiguo? — La cebra, porque está en blanco y negro.",
    "¿Qué le dice una pared a otra pared? — Nos vemos en la esquina.",
    "¿Cuál es el colmo de un astronauta? — Que lo dejen en la luna.",
    "¿Qué le dice un jaguar a otro jaguar? — Jaguar you?",
    "¿Por qué el tomate no toma té? — Porque es tomate.",
    "¿Qué le dijo la cuchara a la gelatina? — ¡No tiembles, cobarde!",
    "¿Cuál es el colmo de un panadero? — Que su hijo sea un bollo.",
    "¿Qué le dice un mango a otro mango? — Mangífico verte.",
    "¿Cómo se llama el campeón de buceo japonés? — Tokofondo. ¿Y el subcampeón? — Kasitoko.",
    "¿Qué le dice un cable a otro cable? — Somos los intocables.",
    "¿Por qué las focas miran siempre hacia arriba? — Porque ahí están los focos.",
    "¿Qué le dijo el uno al cero? — Sin mí no vales nada.",
    "¿Cuál es el colmo de un programador? — Que su mamá le diga que tiene que salir del bucle.",
    "¿Qué hace una vaca pensando? — Leche concentrada.",
    "¿Cómo se dice disparo en árabe? — Ahí-va-la-bala.",
    "¿Qué le dijo la luna al sol? — Tan grande y no te dejan salir de noche.",
    "¿Por qué el esqueleto no fue a la fiesta? — Porque no tenía cuerpo para eso.",
    "¿Qué le dijo el café al azúcar? — Sin ti mi vida es amarga.",
    "¿Cuál es el colmo de un videojuego? — Que no tenga vidas.",
    "¿Qué le dice un pato a otro pato? — Estamos empatados.",
    "¿Por qué la computadora fue al médico? — Porque tenía un virus.",
    "¿Qué le dijo un árbol a otro árbol? — Nos dejaron plantados.",
    "¿Cuál es el colmo de un músico? — Que su novia lo deje por otro de mejor nota.",
]

_pendientes = []


def siguiente_chiste(rng=random):
    """Un chiste al azar sin repetir hasta agotar la colección."""
    if not _pendientes:
        _pendientes.extend(rng.sample(CHISTES, len(CHISTES)))
    return _pendientes.pop()


@tool(
    descripcion="Tells a joke (chiste) when the user asks for one",
    frases=["cuentame un chiste", "cuentame otro chiste", "dime un chiste", "dime otro chiste",
            "echame un chiste", "sabes un chiste", "sabes algun chiste", "otro chiste",
            "hazme reir", "cuentame algo gracioso", "chiste"],
)
def contar_chiste():
    return siguiente_chiste().replace(" — ", " ... ")
