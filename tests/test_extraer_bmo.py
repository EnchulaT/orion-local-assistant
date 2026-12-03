import numpy as np

from voz_bmo.extraer_bmo import minutos_por_umbral, similitud_frase

SR = 16000


def test_minutos_por_umbral():
    r = minutos_por_umbral([(0.9, 60.0), (0.7, 30.0), (0.5, 120.0)], (0.6, 0.8))
    assert r == {0.6: (2, 1.5), 0.8: (1, 1.0)}


def test_frase_larga_con_otro_hablante_cae_por_la_mitad_peor():
    bmo, otro = np.array([1.0, 0.0]), np.array([0.0, 1.0])
    # Huella falsa: la primera mitad «suena» a BMO (valores positivos), la segunda a otro.
    huella = lambda a: (bmo if a.mean() > 0 else otro) if abs(a.mean()) > 0.4 else (bmo + otro) / np.sqrt(2)
    audio = np.concatenate([np.full(2 * SR, 0.5), np.full(2 * SR, -0.5)])
    assert similitud_frase(audio, huella, bmo) == 0.0
    corta = np.full(2 * SR, 0.5)                    # < 3 s: no se parte
    assert similitud_frase(corta, huella, bmo) == 1.0


from voz_bmo.extraer_bmo import pedazos_de_bmo, quitar_solapados


def test_pedazos_de_bmo_corta_donde_entra_otro():
    # 1 s de ventana, paso 0,25 s: 3 s de BMO y luego 2 s de otro personaje.
    puntajes = [0.9] * 9 + [0.3] * 8          # ventana i cubre [0,25*i, 0,25*i + 1]
    pedazos = pedazos_de_bmo(puntajes, 0.25, 1.0, umbral=0.7, min_s=1.0)
    assert len(pedazos) == 1
    a, b = pedazos[0]
    assert a == 0.0 and 2.6 <= b <= 3.4


def test_pedazos_cortos_se_descartan_y_los_cercanos_se_unen():
    puntajes = [0.9] * 5 + [0.3] * 1 + [0.9] * 5 + [0.3] * 12 + [0.9] * 1
    pedazos = pedazos_de_bmo(puntajes, 0.25, 1.0, umbral=0.7, min_s=1.0, unir_s=0.5)
    assert len(pedazos) == 1                   # el hueco de una ventana se une; el último es corto


def test_quitar_solapados():
    assert quitar_solapados([(0, 2), (3, 5), (6, 8)], [(1.5, 3.2)]) == [(6, 8)]


def test_tramo_sin_bmo():
    assert pedazos_de_bmo([0.2, 0.3, 0.1], 0.25, 1.0) == []


from voz_bmo.extraer_bmo import motivo_descarte


def test_filtro_automatico():
    for t, m in (("¡Gracias!", "alucinación de whisper"), ("¡Suscríbete al canal!", "alucinación de whisper"),
                 ("¡Ah! ¡Ah! ¡Ah! ¡Ah!", "repetición"), ("Oh, oh, oh.", "repetición"), ("Wow.", "interjección"),
                 ("So, baby.", "inglés")):
        assert motivo_descarte(t) == m, t
    for t in ("De verdad lo extraño mucho. Extraño a Finn. Extraño a Jake.", "Burbujita.",
              "No, no, no quiero que te vayas", "Conozco dos héroes que te ayudarán."):
        assert motivo_descarte(t) is None, t
