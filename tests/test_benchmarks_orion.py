from datetime import datetime, timedelta

from benchmarks.benchmark_charla import dicho
from benchmarks.sesion_orion import resumen


def test_sesion_separa_web_e_ignora_turnos_fuera_del_log(capsys):
    inicio = datetime.fromisoformat("2026-12-14T20:00:00-05:00")
    fila = dict(fecha=inicio.isoformat(), ruta="atajo", estado="completo", texto="privado",
                rss_mib=100, ms={"fin_habla": 0, "tts_primer_audio": 600})
    web = dict(fila, acciones=[{"nombre": "search_web"}], ms={"fin_habla": 0, "tts_primer_audio": 9000})
    resumen([fila, web, dict(fila, ms={}), dict(fila, fecha=(inicio + timedelta(hours=1)).isoformat())],
            inicio, inicio + timedelta(minutes=1))
    salida = capsys.readouterr().out
    assert "Turnos 3, con latencia de voz 2" in salida
    assert "atajo n=1 mediana 600 ms" in salida
    assert "web n=1 mediana 9000 ms" in salida
    assert "privado" not in salida


def test_charla_ciega_omite_fragmento_truncado():
    assert dicho("Hola. Te quería dec", cortado=True) == "Hola."
    assert dicho("Hola. Todo bien") == "Hola. Todo bien"


def test_corpus_calculo_mide_argumentos_ademas_de_intencion():
    from benchmarks.router_orion import ARGUMENTOS, casos_orion, evaluar
    fila = next(fila for fila in casos_orion() if fila["id"] == "125")
    argumentos = {}
    assert evaluar(fila["texto"], {}, lambda _: None, argumentos) == fila["esperado"]
    assert argumentos == ARGUMENTOS["125"]


def test_reproduccion_prepara_contexto_sin_sumar_tiempo_ni_picos(tmp_path):
    import wave
    import numpy as np
    from audio.wakeword_head import DetectorCabeza
    from benchmarks.probar_orion import reproducir, HZ, WAKE_CHUNK

    class Features:
        def __call__(self, chunk):
            self.voz = bool(chunk.any())

        def get_features(self, n):
            return np.full((1, n, 96), float(self.voz))

    class Cabeza:
        def probabilidad(self, x):
            return [float(x[0])]

    detector = DetectorCabeza(Cabeza(), features=Features(), frames=3)
    clip = tmp_path / "inicio.wav"
    with wave.open(str(clip), "wb") as wav:
        wav.setparams((1, 2, HZ, 0, "NONE", ""))
        wav.writeframes(np.tile(np.array([-4000, 4000], dtype="<i2"), 3 * WAKE_CHUNK // 2).tobytes())
    assert reproducir(clip, detector, 0.9, 0.05, True) == (1, 0.24)
    assert reproducir(clip, detector, 0.9, 0.2, True) == (0, 0.24)


def test_charla_historial_solo_en_el_caso_solicitado():
    from benchmarks.benchmark_charla import hablar

    class Servidor:
        def __init__(self):
            self.turnos = []

        def chat(self, messages, **kwargs):
            self.turnos.append(messages)
            yield {"message": {"content": "Nube."}, "done": True}

    servidor = Servidor()
    previo = [{"role": "user", "content": "Mi gata se llama Nube."},
              {"role": "assistant", "content": "Qué bonito."}]
    hablar(servidor, "Sistema", "¿Y su nombre?", previo)
    hablar(servidor, "Sistema", "Hola")
    assert servidor.turnos[0][1:-1] == previo
    assert [m["content"] for m in servidor.turnos[1]] == ["Sistema", "Hola"]


def test_prueba_orion_respeta_modelo_local(tmp_path, monkeypatch):
    import pytest
    from benchmarks import probar_orion as prueba

    monkeypatch.setattr(prueba, "RAIZ", tmp_path)
    monkeypatch.setattr(prueba, "EVALUACION", tmp_path)
    monkeypatch.setattr(prueba, "load_config", lambda _: {"wake_word_orion": "voz.npz", "wake_word_frames": 4})
    monkeypatch.setattr(prueba.sys, "argv", ["probar_orion"])
    for carpeta in ("positivos/orion_3m", "parecidas", "ambiente"):
        (tmp_path / carpeta).mkdir(parents=True)
        (tmp_path / carpeta / "001.wav").touch()
    (tmp_path / "voz.npz").touch()

    def cargar(modelo, frames):
        assert modelo == tmp_path / "voz.npz" and frames == 4
        raise RuntimeError("modelo local seleccionado")

    monkeypatch.setattr(prueba.DetectorCabeza, "cargar", cargar)
    with pytest.raises(RuntimeError, match="modelo local seleccionado"):
        prueba.main()
