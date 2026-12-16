import threading

import tools
from core import trabajador
from tools import encargar


def test_trabajar_llama_herramientas_y_devuelve_el_texto_final():
    pasos = []

    def chat(mensajes, tools_):
        pasos.append(mensajes[-1])
        if len(pasos) == 1:
            return {"content": "", "tool_calls": [{"function": {"name": "memoria_ram", "arguments": "{}"}}]}
        assert mensajes[-1]["role"] == "tool" and "RAM" in mensajes[-1]["content"]
        return {"content": "Te quedan 8 gigas de RAM libres."}
    assert trabajador.trabajar("cuánta ram tengo", chat, registro=lambda *_: None) == "Te quedan 8 gigas de RAM libres."


def test_ejecutar_no_lanza_y_filtra_argumentos():
    assert "No existe" in trabajador.ejecutar("borrar_todo", {})
    assert "RAM" in trabajador.ejecutar("memoria_ram", {"inventado": 1})
    assert trabajador.ejecutar("buscar_memoria", "no es json")      # argumentos rotos: no revienta


def test_sin_herramientas_que_escriban():
    nombres = {t["function"]["name"] for t in trabajador.esquemas()}
    assert nombres == set(trabajador.HERRAMIENTAS)
    assert not any(p in n for n in nombres for p in ("borrar", "escribir", "matar", "kill", "rm"))


def test_atajos_de_encargar():
    assert tools.match_shortcut("Encárgate de ver cuánto disco me queda", {}) == \
        ("encargar", {"tarea": "ver cuánto disco me queda"})
    hit = tools.match_shortcut("revisa qué programas gastan más memoria y me avisas", {})
    assert hit[0] == "encargar"
    assert tools.match_shortcut("busca perros y me avisas", {})[0] == "search_web"


def test_encargar_trabaja_en_segundo_plano_y_avisa(monkeypatch):
    listo = threading.Event()
    dicho = []

    class Avisos:
        def avisar(self, msg):
            dicho.append(msg)
            listo.set()

    class Ctx:
        config = {"encargar_activo": True}
        avisos = Avisos()
    monkeypatch.setattr(encargar, "preparar_chat", lambda cfg: (lambda m, t: {"content": "Todo bien."}, lambda: None))
    assert encargar.handle_encargar({"tarea": "mira el disco"}, Ctx()) == "SAY::Dale, me encargo y te aviso."
    assert listo.wait(5)
    assert dicho == ["Ya terminé lo que me encargaste. Todo bien."]
