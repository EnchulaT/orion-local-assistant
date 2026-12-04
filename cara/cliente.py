"""Lado del agente de la cara de BMO: lanza cara/ventana.py y le manda órdenes.

`TraductorCara` (puro, sin ventana) decide qué orden mandar según el estado del agente y el texto
de la respuesta. `CaraBMO` maneja el subproceso; si la ventana no arranca o se muere, lo dice una
vez en el log y el agente sigue como si nada.
"""
import json
import subprocess
import threading
import time
from pathlib import Path

from core.state import BotStates

VENTANA = Path(__file__).resolve().parent / "ventana.py"
PYTHON_SISTEMA = "/usr/bin/python3"  # trae gi + WebKit2; el venv no

LARGO_EXPLICANDO = 140  # caracteres de respuesta a partir de los cuales habla «explicando»


def forma_de_hablar(texto):
    """'alegre' si la respuesta tiene «!» o risas, 'explicando' si es larga, si no 'charla'."""
    t = (texto or "").lower()
    if "!" in t or "jaja" in t or "jeje" in t:
        return "alegre"
    if len(t.strip()) >= LARGO_EXPLICANDO:
        return "explicando"
    return "charla"


class TraductorCara:
    """Estado del agente + texto de la respuesta -> órdenes para la cara (dicts) o None."""

    ESTADOS = {
        BotStates.WARMUP: {"grande": False, "expresion": "pensando"},
        BotStates.IDLE: {"grande": False, "reposo": True},
        BotStates.LISTENING: {"grande": True, "expresion": "escuchando"},
        BotStates.THINKING: {"grande": True, "expresion": "pensando"},
        BotStates.CAPTURING: {"grande": True, "expresion": "sorprendido"},
        BotStates.ERROR: {"grande": True, "expresion": "preocupado"},
    }

    def __init__(self):
        self.estado = None
        self.texto = ""
        self.forma = None

    def cambiar_estado(self, estado):
        anterior, self.estado = self.estado, estado
        if estado == BotStates.SPEAKING:
            if anterior == BotStates.SPEAKING and self.forma:
                return None  # sigue hablando igual
            self.forma = forma_de_hablar(self.texto)
            return {"grande": True, "hablar": self.forma}
        if estado in (BotStates.LISTENING, BotStates.IDLE):
            self.texto, self.forma = "", None  # turno nuevo
        else:
            self.forma = None
        orden = self.ESTADOS.get(estado)
        return dict(orden) if orden else None

    def texto_respuesta(self, fragmento):
        """Texto que BMO va diciendo. Si cambia la forma de hablar mientras habla, la nueva orden."""
        self.texto += fragmento or ""
        if self.estado != BotStates.SPEAKING:
            return None
        forma = forma_de_hablar(self.texto)
        if forma == self.forma:
            return None
        self.forma = forma
        return {"hablar": forma}


class CaraBMO:
    def __init__(self, python=PYTHON_SISTEMA, ventana=VENTANA):
        self.python, self.ventana = python, ventana
        self.proc = None
        self.traductor = TraductorCara()
        self._lock = threading.Lock()
        self._avisado = False

    def iniciar(self, espera_s=1.5):
        """Lanza la ventana. False si no arrancó (falta gi/WebKit, sin pantalla...)."""
        try:
            # Sesión aparte: el Ctrl+C del terminal es para el agente; la ventana se cierra sola
            # cuando el agente cierra su stdin (o muere).
            self.proc = subprocess.Popen([self.python, str(self.ventana)], stdin=subprocess.PIPE,
                                         text=True, bufsize=1, start_new_session=True)
        except OSError as e:
            print(f"[CARA] No se pudo lanzar la ventana: {e}", flush=True)
            return False
        time.sleep(espera_s)
        if self.proc.poll() is not None:
            print(f"[CARA] La ventana se cerró al arrancar (código {self.proc.returncode}).", flush=True)
            self.proc = None
            return False
        print("[CARA] Ventana de la cara en marcha.", flush=True)
        return True

    @property
    def viva(self):
        return self.proc is not None and self.proc.poll() is None

    def enviar(self, orden):
        if not orden:
            return
        with self._lock:
            if not self.viva:
                if self.proc is not None and not self._avisado:
                    print("[CARA] La ventana de la cara se cerró; BMO sigue sin ella.", flush=True)
                    self._avisado = True
                return
            try:
                self.proc.stdin.write(json.dumps(orden, ensure_ascii=False) + "\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                pass

    # --- la «vista» que usa agent.py (los mismos métodos que gui.ventana_tk.VistaTk) ---
    def estado(self, estado, msg="", cam_path=None):
        self.enviar(self.traductor.cambiar_estado(estado))

    def texto_usuario(self, texto):
        pass   # la cara no muestra lo que dijiste

    def inicio_respuesta(self):
        pass

    def respuesta(self, fragmento):
        self.enviar(self.traductor.texto_respuesta(fragmento))

    def fin_respuesta(self):
        pass

    def buscar(self, consulta):
        self.enviar({"buscar": consulta or "..."})

    def fin_busqueda(self):
        self.enviar({"buscar": None})

    def timer(self, segundos):
        self.enviar({"timer": int(segundos)})

    def alternar_escondida(self):
        self.enviar({"esconder": "alternar"})

    def esconder(self, si=True):
        self.enviar({"esconder": bool(si)})

    def cerrar(self):
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            proc.stdin.close()  # la ventana se cierra sola al ver stdin cerrado
            proc.wait(timeout=2)
        except Exception:
            proc.kill()
