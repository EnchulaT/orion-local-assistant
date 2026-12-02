from llm.memory import contexto_reciente


def u(t):
    return {"role": "user", "content": t}


def a(t):
    return {"role": "assistant", "content": t}


def test_comandos_sin_respuesta_no_entran_al_contexto():
    # Caso real del log: cuatro comandos de herramienta guardan solo el mensaje del usuario.
    memoria = [u("PON, Bad Bunny, and YouTube."), u("Dímela ahora."), u("Abro un iballe."), u("Abre Netflix en la tele.")]
    assert contexto_reciente(memoria, 2) == []


def test_conserva_los_ultimos_pares_completos():
    memoria = [u("hola"), a("¡hola!"), u("¿y tú?"), a("bien"), u("gracias"), a("de nada")]
    assert contexto_reciente(memoria, 2) == [u("¿y tú?"), a("bien"), u("gracias"), a("de nada")]


def test_descarta_huerfanos_pero_mantiene_pares_intercalados():
    memoria = [u("clima en Cali"), a("Hace calor."), u("abre spotify"), u("¿y mañana?"), a("Lloverá.")]
    assert contexto_reciente(memoria, 2) == [u("clima en Cali"), a("Hace calor."), u("¿y mañana?"), a("Lloverá.")]


def test_ignora_vacios_otros_roles_y_cero_turnos():
    memoria = [{"role": "tool", "content": "x"}, u(""), u("hola"), a("¡hola!")]
    assert contexto_reciente(memoria, 2) == [u("hola"), a("¡hola!")]
    assert contexto_reciente(memoria, 0) == []
    assert contexto_reciente([], 2) == []
