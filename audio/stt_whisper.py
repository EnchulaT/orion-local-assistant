"""STT con whisper.cpp: un whisper-server persistente (el modelo se carga una vez) y, si no está o
falla, whisper-cli por turno.

Decodificación rápida para comandos cortos: greedy (beam 1, best_of 1), sin fallback de
temperatura y ventana de audio acotada a `max_record_time` (`audio_ctx`). La sesión HTTP se
reutiliza entre turnos.
"""
import os
import re
import subprocess
import time
from pathlib import Path

from core.timing import step_timer

try:
    import requests
except ImportError:
    requests = None

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WHISPER_NUM_THREAD = max(4, min(8, os.cpu_count() or 4))
DEFAULT_WHISPER_SERVER_BIN = str(REPO_ROOT / "whisper.cpp/build/bin/whisper-server")
DEFAULT_WHISPER_CLI_BIN = str(REPO_ROOT / "whisper.cpp/build/bin/whisper-cli")
DEFAULT_WHISPER_SERVER_PUBLIC_DIR = str(REPO_ROOT / "whisper.cpp/examples/server/public")
DEFAULT_WHISPER_SERVER_HOST = "127.0.0.1"
DEFAULT_WHISPER_SERVER_PORT = 8178
# large-v3-turbo por Vulkan puede tardar en el primer arranque (compila shaders): solo se paga una vez.
DEFAULT_WHISPER_SERVER_STARTUP_TIMEOUT = 45.0
DEFAULT_STT_MODEL = str(REPO_ROOT / "whisper.cpp/models/ggml-base.bin")


def entorno_whisper(binario):
    """Entorno para lanzar un binario de whisper.cpp: agrega su carpeta (donde están libwhisper.so
    y libggml*.so) a LD_LIBRARY_PATH. Sin esto, fuera de start_agent.sh (benchmarks, scripts)
    whisper no arranca y la transcripción sale vacía."""
    env = dict(os.environ)
    carpeta = str(Path(binario).resolve().parent)
    actual = env.get("LD_LIBRARY_PATH", "")
    if carpeta not in actual.split(":"):
        env["LD_LIBRARY_PATH"] = carpeta + (":" + actual if actual else "")
    return env


def texto_de_whisper_cli(salida):
    """Une los segmentos que imprime whisper-cli («[00:00.000 --> 00:02.000]  texto»)."""
    segmentos = []
    for linea in salida.splitlines():
        linea = linea.strip()
        if linea.startswith("[") and "]" in linea:
            linea = linea.split("]", 1)[1].strip()
        if linea:
            segmentos.append(linea)
    return re.sub(r"\s+", " ", " ".join(segmentos)).strip()


class WhisperSTT:
    """Administra whisper-server y transcribe con él, o con whisper-cli de respaldo."""

    def __init__(self, config=None):
        self.config = config or {}
        c = self.config
        self.server_bin = c.get("whisper_server_bin", DEFAULT_WHISPER_SERVER_BIN)
        self.cli_bin = c.get("whisper_cli_bin", DEFAULT_WHISPER_CLI_BIN)
        self.public_dir = c.get("whisper_server_public", DEFAULT_WHISPER_SERVER_PUBLIC_DIR)
        self.host = c.get("whisper_server_host", DEFAULT_WHISPER_SERVER_HOST)
        self.port = int(c.get("whisper_server_port", DEFAULT_WHISPER_SERVER_PORT))
        self.threads = int(c.get("whisper_threads", DEFAULT_WHISPER_NUM_THREAD))
        self.startup_timeout = float(c.get("whisper_startup_timeout", DEFAULT_WHISPER_SERVER_STARTUP_TIMEOUT))
        self.beam_size = int(c.get("whisper_beam_size", 1))
        self.best_of = int(c.get("whisper_best_of", 1))
        self.no_fallback = bool(c.get("whisper_no_fallback", True))
        # Ventana de audio: 50 posiciones por segundo + margen, entre 256 y 1500 (la completa).
        default_ctx = min(1500, max(256, int(float(c.get("max_record_time", 15.0)) * 50) + 32))
        self.audio_ctx = int(c.get("whisper_audio_ctx", default_ctx))

        self._session = requests.Session() if requests is not None else None
        self.server_proc = None
        self.server_ready = False

    # --- parámetros comunes de server y cli ---

    @property
    def modelo(self):
        return self.config.get("stt_model", DEFAULT_STT_MODEL)

    @property
    def idioma(self):
        idioma = self.config.get("stt_language", "es")
        return idioma if idioma and idioma.lower() != "auto" else None

    def _flags(self, prompt):
        flags = ["-m", self.modelo, "-t", str(self.threads), "-sns", "-nt",
                 "-bs", str(self.beam_size), "-bo", str(self.best_of)]
        if self.no_fallback:
            flags.append("-nf")
        if 0 < self.audio_ctx < 1500:
            flags.extend(["-ac", str(self.audio_ctx)])
        if self.idioma:
            flags.extend(["-l", self.idioma])
        if prompt:
            flags.extend(["--prompt", prompt])
        return flags

    # --- servidor ---

    def start_server(self):
        """Levanta whisper-server una sola vez. Si no se puede, queda whisper-cli por turno."""
        if self._session is None:
            print("[STT] Paquete 'requests' no instalado -- whisper-server desactivado, "
                  "usando whisper-cli por turno.", flush=True)
            return
        if not os.path.exists(self.server_bin):
            print(f"[STT] whisper-server no encontrado en '{self.server_bin}' -- usando whisper-cli por turno.",
                  flush=True)
            return
        if not os.path.exists(self.modelo):
            return

        cmd = [self.server_bin, *self._flags(self.config.get("stt_initial_prompt", "")),
               "--host", self.host, "--port", str(self.port), "--public", self.public_dir]
        try:
            with step_timer(f"Arranque whisper-server ({os.path.basename(self.modelo)})"):
                self.server_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                    env=entorno_whisper(self.server_bin))
                health_url = f"http://{self.host}:{self.port}/health"
                deadline = time.time() + self.startup_timeout
                while time.time() < deadline and self.server_proc.poll() is None:
                    try:
                        if self._session.get(health_url, timeout=0.5).ok:
                            self.server_ready = True
                            break
                    except requests.exceptions.RequestException:
                        pass
                    time.sleep(0.2)
        except Exception as e:
            print(f"[STT] No se pudo iniciar whisper-server: {e}", flush=True)
            self.server_proc = None

        if self.server_ready:
            print(f"[STT] whisper-server listo en {self.host}:{self.port} "
                  f"(audio_ctx={self.audio_ctx}, bs={self.beam_size}) -- modelo cargado una sola vez.", flush=True)
        else:
            print("[STT] whisper-server no respondió a tiempo -- usando whisper-cli por turno.", flush=True)
            self.stop_server()

    def stop_server(self):
        """Detiene whisper-server si está activo."""
        if self.server_proc:
            try:
                self.server_proc.terminate()
                self.server_proc.wait(timeout=2)
            except Exception:
                try:
                    self.server_proc.kill()
                except Exception:
                    pass
        self.server_proc = None
        self.server_ready = False

    # --- transcribir ---

    def transcribe(self, filename, prompt_override=None):
        """Texto del archivo ("" si no se pudo). `prompt_override` reemplaza a stt_initial_prompt."""
        print("Transcribing...", flush=True)
        if not os.path.exists(self.modelo):
            print(f"[STT ERROR] Model not found at '{self.modelo}'.", flush=True)
            return ""
        prompt = prompt_override if prompt_override is not None else self.config.get("stt_initial_prompt", "")

        if self.server_ready:
            texto = self._transcribe_via_server(filename, prompt)
            if texto is not None:
                print(f"Heard: '{texto}'", flush=True)
                return texto
            print("[STT] whisper-server no respondió, usando whisper-cli para el resto de la sesión.", flush=True)
            self.server_ready = False

        try:
            with step_timer(f"Transcripción, whisper-cli ({os.path.basename(self.modelo)})"):
                result = subprocess.run([self.cli_bin, *self._flags(prompt), "-f", filename],
                                        capture_output=True, text=True, env=entorno_whisper(self.cli_bin))
            texto = texto_de_whisper_cli(result.stdout)
            print(f"Heard: '{texto}'", flush=True)
            return texto
        except Exception as e:
            print(f"Transcription Error: {e}", flush=True)
            return ""

    def _transcribe_via_server(self, filename, prompt):
        """POST a /inference de whisper-server; None si falla (y se pasa a whisper-cli)."""
        data = {"response_format": "json"}
        if self.idioma:
            data["language"] = self.idioma
        if prompt:
            data["prompt"] = prompt
        try:
            with step_timer("Transcripción, whisper-server (modelo ya cargado)"):
                with open(filename, "rb") as f:
                    resp = self._session.post(f"http://{self.host}:{self.port}/inference",
                                              files={"file": f}, data=data, timeout=30)
                resp.raise_for_status()
                return re.sub(r"\s+", " ", resp.json().get("text", "")).strip()
        except Exception as e:
            print(f"[STT] Error consultando whisper-server: {e}", flush=True)
            return None
