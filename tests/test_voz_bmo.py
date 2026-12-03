from voz_bmo.preparar import FRAME_S, segmentar


def frames(segundos):
    return round(segundos / FRAME_S)


def probs(*tramos):
    """tramos: (segundos, es_voz) -> lista de probabilidades por frame."""
    out = []
    for seg, voz in tramos:
        out += [0.9 if voz else 0.05] * frames(seg)
    return out


def test_dos_frases_separadas_por_silencio():
    p = probs((0.3, False), (2.0, True), (1.0, False), (2.0, True), (0.3, False))
    assert len(segmentar(p)) == 2


def test_pausa_corta_no_parte_la_frase():
    p = probs((2.0, True), (0.2, False), (2.0, True))
    assert len(segmentar(p)) == 1


def test_frase_larga_se_parte_en_su_pausa():
    p = probs((7.0, True), (0.3, False), (7.0, True))      # 14,3 s sin pausa >= 0,35 s
    segs = segmentar(p, max_clip_s=12.0)
    assert len(segs) == 2 and all((b - a) * FRAME_S <= 12.0 for a, b in segs)
    assert abs(segs[0][1] * FRAME_S - 7.15) < 0.2            # corta en medio de la pausa


def test_frase_muy_corta_se_descarta():
    p = probs((0.5, True), (1.0, False), (2.0, True))
    assert len(segmentar(p, min_clip_s=1.0)) == 1
