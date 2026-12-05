from audio.transcripcion import Transcriptor
import audio.transcripcion as tr


class Motor:
    def __init__(self, texto):
        self.texto = texto
        self.llamadas = []

    def transcribe(self, ruta, prompt_override=None):
        self.llamadas.append(prompt_override)
        return self.texto


class Oyente:
    def __init__(self, texto):
        self.texto = texto
        self.descartado = False

    def terminar(self):
        return self.texto

    def descartar(self):
        self.descartado = True


def nuevo(whisper="de whisper", config=None):
    return Transcriptor(config or {"stt_respaldo_pico_min": 0.02}, whisper=Motor(whisper))


def test_sin_motor_alterno_usa_whisper():
    t = nuevo()
    assert t.transcribir("x.wav") == "de whisper"


def test_parakeet_con_texto_no_llama_a_whisper():
    t = nuevo()
    t.parakeet = Motor("hola")
    assert t.transcribir("x.wav") == "hola" and t.whisper.llamadas == []


def test_respaldo_solo_si_hubo_nivel_y_sin_alucinaciones(monkeypatch):
    t = nuevo()
    t.parakeet = Motor("")
    monkeypatch.setattr(tr, "_pico_wav", lambda ruta: 0.001)
    assert t.transcribir("x.wav") is None and t.whisper.llamadas == []          # muy bajo: ni lo intenta
    monkeypatch.setattr(tr, "_pico_wav", lambda ruta: 0.5)
    assert t.transcribir("x.wav") == "de whisper"
    t.whisper.texto = "¿Cuáles son las que se han hecho?"
    assert t.transcribir("x.wav") is None                                        # alucinación típica


def test_oyente_en_vivo_y_confirmacion():
    t = nuevo()
    t.guardar_oyente(Oyente("sí, dale"), hubo_audio=True)
    assert t.transcribir("x.wav", prompt_confirmacion="sí, no") == "sí, dale"
    assert t.whisper.llamadas == []                                               # claro: no espera a whisper
    t.guardar_oyente(Oyente("mmm"), hubo_audio=True)
    assert t.transcribir("x.wav", prompt_confirmacion="sí, no") == "de whisper"
    assert t.whisper.llamadas == ["sí, no"]


def test_oyente_sin_audio_o_reemplazado_se_descarta():
    t = nuevo()
    o = Oyente("x")
    t.guardar_oyente(o, hubo_audio=False)
    assert o.descartado
    o2 = Oyente("y")
    t.guardar_oyente(o2, hubo_audio=True)
    assert t.nuevo_oyente() is None and o2.descartado                             # sin Nemotron: None


def test_ultimo_motor_de_whisper_y_de_parakeet(tmp_path):
    ruta = tmp_path / "t.wav"
    _wav_silencio(ruta)
    t = nuevo("de whisper")
    t.transcribir(str(ruta))
    assert t.ultimo_motor == "whisper"
    t = nuevo("de whisper")
    t.parakeet = Motor("hola")
    t.transcribir(str(ruta))
    assert t.ultimo_motor == "Parakeet"


def test_ultimo_motor_de_oyente_en_vivo(tmp_path):
    ruta = tmp_path / "t.wav"
    _wav_silencio(ruta)
    t = nuevo()
    t._oyente = Oyente("hola")
    t.transcribir(str(ruta))
    assert t.ultimo_motor == "Nemotron"


def _wav_silencio(ruta):
    import wave
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 1600)


def test_aplica_las_correcciones_personales(tmp_path):
    ruta = tmp_path / "t.wav"
    _wav_silencio(ruta)
    t = Transcriptor({"stt_respaldo_pico_min": 0.02, "stt_correcciones": {"bimo": "BMO"}},
                     whisper=Motor("Bimo, abre la tele"))
    assert t.transcribir(str(ruta)) == "BMO, abre la tele"
