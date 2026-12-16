from core import memoria_auto as ma
from core import memoria_larga


def test_filtro_deja_pasar_solo_datos_personales():
    for si in ("me gusta el café sin azúcar", "Mi hermana se llama Ana", "vivo en Cali",
               "soy alérgica al maní", "tengo dos gatos", "no me gusta el reguetón", "estudio ingeniería"):
        assert ma.parece_dato(si), si
    for no in ("qué hora es", "prende la tele", "tengo hambre", "cuéntame un chiste", "", None,
               "mi mamá está enferma hoy", "me gusta mucho esta canción", "estoy cansada de mi trabajo"):
        assert not ma.parece_dato(no), no


def test_limpiar_respuesta():
    assert ma.limpiar_respuesta("«Le gusta el café sin azúcar»") == "Le gusta el café sin azúcar."
    assert ma.limpiar_respuesta("NADA") is None
    assert ma.limpiar_respuesta("Nada.") is None
    assert ma.limpiar_respuesta("ok") is None
    assert ma.limpiar_respuesta("No tengo información sobre tus gustos o familia.") is None
    assert ma.limpiar_respuesta("¿Qué tipo de café te gusta?") is None
    assert ma.limpiar_respuesta("No le gusta el reguetón.") == "No le gusta el reguetón."
    assert ma.limpiar_respuesta("Le gusta el reguetón.") == "Le gusta el reguetón."
    assert ma.limpiar_respuesta("Su hermana se llama Ana.\nOtra línea") == "Su hermana se llama Ana."


def test_extraer_no_llama_al_llm_si_el_filtro_no_pasa():
    llamadas = []
    assert ma.extraer("qué hora es", lambda c: llamadas.append(c) or "x") is None
    assert llamadas == []
    assert ma.extraer("mi perro se llama Toby", lambda c: "Su perro se llama Toby.") == "Su perro se llama Toby."


def test_guardar_en_segundo_plano(tmp_path):
    ruta = tmp_path / "m.db"
    assert ma.guardar_en_segundo_plano("prende la tele", lambda c: "x", ruta) is None
    hilo = ma.guardar_en_segundo_plano("vivo en Cali", lambda c: "Vive en Cali.", ruta)
    hilo.join(5)
    assert memoria_larga.listar(ruta, origen="auto") == ["Vive en Cali"]
    # un LLM que falla no revienta nada
    hilo = ma.guardar_en_segundo_plano("vivo en Palmira", lambda c: 1 / 0, ruta)
    hilo.join(5)
    assert memoria_larga.listar(ruta) == ["Vive en Cali"]


def test_frase_limpia_y_guardado_sin_llm(tmp_path):
    assert ma.frase_limpia("Oye Oriel, vivo en Cali, por favor") == "vivo en Cali"
    assert ma.frase_limpia("bmo") is None
    ruta = tmp_path / "m.db"
    hilo = ma.guardar_en_segundo_plano("Oye, mi hermana se llama Ana", ruta=ruta)
    hilo.join(5)
    assert memoria_larga.listar(ruta, origen="auto") == ["mi hermana se llama Ana"]
