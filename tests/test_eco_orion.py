"""A09: el análisis de la sesión de eco (sin micrófono ni PipeWire)."""
import numpy as np

from benchmarks import eco_orion as e

HZ = e.HZ
T = np.arange(12 * HZ) / HZ


def tono(f, a):
    return (a * np.sin(2 * np.pi * f * T)).astype(np.float32)


def ruido(a, seed=0):
    return (np.random.default_rng(seed).normal(0, a, len(T))).astype(np.float32)


def test_rechazo_del_eco_se_mide_contra_el_micro_crudo():
    ref = tono(440, 0.3)
    m = e.analizar_fase("musica", False, {"mic": ref * 0.5 + ruido(0.001), "aec": ref * 0.02 + ruido(0.001), "ref": ref})
    assert 20 < m["rechazo_db"] < 30
    assert m["corr_mic_ref"] > 0.9 and m["corr_aec_ref"] < m["corr_mic_ref"]
    assert not m["realimentacion"]


def test_voz_usa_percentil_alto_y_no_la_mediana():
    voz = tono(300, 0.2) * (np.sin(2 * np.pi * 1.0 * T) > 0)             # habla con pausas
    m = e.analizar_fase("voz", True, {"mic": voz, "aec": voz * 0.9, "ref": np.zeros_like(voz)})
    assert m["mic_dbfs"] > -20 and abs(m["rechazo_db"] - 0.9) < 1.5


def test_realimentacion_se_detecta_si_la_fuente_se_dispara():
    crece = (tono(1000, 1.0) * np.linspace(0.001, 1, len(T))).astype(np.float32)
    m = e.analizar_fase("silencio", False, {"mic": ruido(0.001), "aec": crece, "ref": ruido(0.001)})
    assert m["realimentacion"]


def _fase(clave, mic, aec, voz=False, rea=False):
    return {"fase": clave, "voz": voz, "mic_dbfs": mic, "aec_dbfs": aec, "rechazo_db": round(mic - aec, 1),
            "realimentacion": rea}


def test_veredicto_cumple_y_falla_por_cada_criterio():
    buenas = [_fase("silencio", -70, -70), _fase("musica", -25, -50), _fase("video", -28, -52),
              _fase("voz", -20, -22, True), _fase("voz_musica", -19, -23, True)]
    assert e.veredicto(buenas)["cumple"]
    poco_rechazo = [*buenas[:2], _fase("video", -28, -30), *buenas[3:]]
    assert not e.veredicto(poco_rechazo)["cumple"]
    voz_mutilada = [*buenas[:3], _fase("voz", -20, -35, True), buenas[4]]
    assert not e.veredicto(voz_mutilada)["cumple"]
    assert not e.veredicto([*buenas, _fase("voz_video", -20, -22, True, rea=True)])["cumple"]
    assert not e.veredicto([])["cumple"]


def test_sesion_incluye_musica_y_video():
    assert {c for c, _, _ in e.SESION} >= {"musica", "video", "voz", "voz_musica", "voz_video"}


def test_correlacion_encuentra_el_eco_con_retardo():
    ref = ruido(0.1, seed=3)
    con_retardo = np.concatenate([np.zeros(1600, dtype=np.float32), ref[:-1600]])      # 100 ms
    assert e.correlacion(con_retardo, ref) > 0.9
    assert e.correlacion(ruido(0.1, seed=4), ref) < 0.1
