"""Vista de la culebrita (lado del agente): lanza ui/ventana_culebrita.py y le manda estados.

`estado_culebrita` (puro) traduce el estado del agente al de la culebrita. `VistaCulebrita` tiene los
mismos métodos que gui/vista_consola.VistaConsola; si la ventana no arranca o se muere, lo dice una
vez en el log y el agente sigue como si nada.
"""
import json
import subprocess
import threading
import time
from pathlib import Path

from core.animo import animo_de
from core.state import BotStates

VENTANA = Path(__file__).resolve().parent / "ventana_culebrita.py"
PYTHON_SISTEMA = "/usr/bin/python3"  # trae gi + WebKit2; el venv no

ESTADOS = {
    BotStates.WARMUP: "pensando",
    BotStates.IDLE: "reposo",
    BotStates.LISTENING: "escuchando",
    BotStates.THINKING: "pensando",
    BotStates.SPEAKING: "hablando",
    BotStates.CAPTURING: "escuchando",
    BotStates.ERROR: "enojado",
}


def estado_culebrita(estado):
    return ESTADOS.get(estado)


class VistaCulebrita:
    def __init__(self, python=PYTHON_SISTEMA, ventana=VENTANA, orion=False):
        self.orion = orion
        self.python, self.ventana = python, ventana
        self.proc = None
        self._ultimo = None
        self._buscando = False
        self._animo = None      # «enojado»/«carino» durante el turno (core/animo.py)
        self._lock = threading.Lock()
        self._avisado = False

    def iniciar(self, espera_s=1.5):
        """Lanza la ventana. False si no arrancó (falta gi/WebKit, sin pantalla...)."""
        try:
            # Sesión aparte: el Ctrl+C del terminal es para el agente; la ventana se cierra sola
            # cuando el agente cierra su stdin (o muere).
            opciones = ["--orion"] if self.orion else []
            self.proc = subprocess.Popen([self.python, str(self.ventana), *opciones], stdin=subprocess.PIPE,
                                         text=True, bufsize=1, start_new_session=True)
        except OSError as e:
            print(f"[CULEBRITA] No se pudo lanzar la ventana: {e}", flush=True)
            return False
        time.sleep(espera_s)
        if self.proc.poll() is not None:
            print(f"[CULEBRITA] La ventana se cerró al arrancar (código {self.proc.returncode}).", flush=True)
            self.proc = None
            return False
        print("[CULEBRITA] Ventana en marcha.", flush=True)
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
                    print("[CULEBRITA] La ventana se cerró; sigo sin ella.", flush=True)
                    self._avisado = True
                return
            try:
                self.proc.stdin.write(json.dumps(orden, ensure_ascii=False) + "\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                pass

    def _poner(self, estado):
        if estado and estado != self._ultimo:
            self._ultimo = estado
            self.enviar({"estado": estado})

    # --- la «vista» que usa agent.py (los mismos métodos que VistaConsola) ---
    def estado(self, estado, msg="", cam_path=None):
        if self._buscando and estado == BotStates.THINKING:
            return                    # buscando sigue hasta que termine la búsqueda
        if estado == BotStates.IDLE:
            self._animo = None        # el ánimo dura lo que dura el turno
        elif self._animo and estado in (BotStates.THINKING, BotStates.SPEAKING):
            self._poner(self._animo)
            return
        self._poner(estado_culebrita(estado))

    def texto_usuario(self, texto):
        """Con una grosería se enoja y con un cumplido se pone cariñosa hasta que acabe el turno."""
        self._animo = animo_de(texto)
        if self._animo:
            self._poner(self._animo)

    def inicio_respuesta(self):
        pass

    def respuesta(self, fragmento):
        pass

    def fin_respuesta(self):
        pass

    def buscar(self, consulta):
        self._buscando = True
        self._poner("buscando")

    def fin_busqueda(self):
        self._buscando = False

    def timer(self, segundos):
        pass

    def mostrar(self, visible):
        """«Ocúltate» / «aparece» (tools/culebrita.py): esconde o muestra la ventana."""
        self.enviar({"visible": bool(visible)})

    def cerrar(self):
        with self._lock:
            if self.proc is not None:
                try:
                    self.proc.stdin.close()     # la ventana se cierra sola al ver stdin cerrado
                except OSError:
                    pass
