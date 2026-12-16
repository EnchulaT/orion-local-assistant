import time

from audio.oyente_cola import OyenteCola
from core.turnos import es_eco, sin_conector_inicial


def test_es_eco():
    dicho = ["En Cali hoy hay sol y unos 28 grados.", "Mañana podría llover en la tarde."]
    assert es_eco("hoy hay sol y unos 28 grados", dicho)
    assert es_eco("mañana podría llover", dicho)
    assert not es_eco("préndeme el televisor", dicho)
    assert not es_eco("sí", dicho)


def test_sin_conector_inicial():
    assert sin_conector_inicial("y préndeme el televisor") == "Préndeme el televisor"
    assert sin_conector_inicial("Y luego abre Spotify") == "Abre Spotify"
    assert sin_conector_inicial("abre youtube") == "Abre youtube"


def _oyente(oido, dicho=(), aceptar=lambda r, t: (True, "ok")):
    pendientes = list(oido)
    return OyenteCola(grabar=lambda parar: "x.wav" if pendientes else None,
                      transcribir=lambda ruta: pendientes.pop(0),
                      aceptar=aceptar, dicho=lambda: list(dicho))


def test_anota_lo_tuyo_y_descarta_el_eco_y_la_basura():
    o = _oyente(["En Cali hoy hay sol", "y préndeme el televisor", "[Música]", "abre spotify"],
                dicho=["En Cali hoy hay sol y unos 28 grados."])
    for _ in range(4):
        o.oir_una_vez()
    assert o.textos == ["Préndeme el televisor", "Abre spotify"]


def test_respeta_el_filtro_de_charla():
    o = _oyente(["pon música"], aceptar=lambda r, t: (False, "lejos del micrófono"))
    o.oir_una_vez()
    assert o.textos == []


def test_hilo_para_y_devuelve_la_cola():
    o = _oyente(["busca noticias"]).iniciar()
    time.sleep(0.1)
    assert o.parar(espera_s=2) == ["Busca noticias"]
