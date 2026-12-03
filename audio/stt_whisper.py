"""Motor de Speech-to-Text (STT) con whisper.cpp persistente y fallback a CLI."""
import os
import re
import time
import subprocess
import contextlib
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None

# Hardware threads
_CPU_COUNT = os.cpu_count() or 4
DEFAULT_WHISPER_NUM_THREAD = max(4, min(8, _CPU_COUNT))

# Whisper server defaults
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WHISPER_SERVER_BIN = str(REPO_ROOT / "whisper.cpp/build/bin/whisper-server")
DEFAULT_WHISPER_CLI_BIN = str(REPO_ROOT / "whisper.cpp/build/bin/whisper-cli")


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
DEFAULT_WHISPER_SERVER_PUBLIC_DIR = str(REPO_ROOT / "whisper.cpp/examples/server/public")
DEFAULT_WHISPER_SERVER_HOST = "127.0.0.1"
DEFAULT_WHISPER_SERVER_PORT = 8178
DEFAULT_WHISPER_SERVER_STARTUP_TIMEOUT = 45.0

# Hallucinations filter
WHISPER_HALLUCINATIONS = {
    "suscribete", "suscribete al canal", "suscribanse",
    "gracias por ver", "gracias por ver el video",
    "like y suscribete", "no olvides suscribirte",
}


@contextlib.contextmanager
def _step_timer(label):
    t0 = time.time()
    now_str = time.strftime("%H:%M:%S") + f".{int((t0 % 1) * 1000):03d}"
    print(f"[TIMING] {label}: inicio {now_str}", flush=True)
    try:
        yield
    finally:
        print(f"[TIMING] {label}: {time.time() - t0:.2f}s", flush=True)


class WhisperSTT:
    """Administra el servidor whisper.cpp y realiza transcripciones con fallback a CLI."""

    def __init__(self, config=None):
        self.config = config or {}
        self.server_bin = self.config.get("whisper_server_bin", DEFAULT_WHISPER_SERVER_BIN)
        self.cli_bin = self.config.get("whisper_cli_bin", DEFAULT_WHISPER_CLI_BIN)
        self.public_dir = self.config.get("whisper_server_public", DEFAULT_WHISPER_SERVER_PUBLIC_DIR)
        self.host = self.config.get("whisper_server_host", DEFAULT_WHISPER_SERVER_HOST)
        self.port = int(self.config.get("whisper_server_port", DEFAULT_WHISPER_SERVER_PORT))
        self.threads = int(self.config.get("whisper_threads", DEFAULT_WHISPER_NUM_THREAD))
        self.startup_timeout = float(self.config.get("whisper_startup_timeout", DEFAULT_WHISPER_SERVER_STARTUP_TIMEOUT))

        self.server_proc = None
        self.server_ready = False

    def start_server(self):
        """Levanta whisper-server una sola vez. No falla fatalmente si no se puede iniciar."""
        if requests is None:
            print(
                "[STT] Paquete 'requests' no instalado -- whisper-server "
                "desactivado, usando whisper-cli por turno.",
                flush=True,
            )
            return

        if not os.path.exists(self.server_bin):
            print(
                f"[STT] whisper-server no encontrado en '{self.server_bin}' -- "
                f"usando whisper-cli por turno.",
                flush=True,
            )
            return

        stt_model = self.config.get("stt_model", str(REPO_ROOT / "whisper.cpp/models/ggml-base.bin"))
        if not os.path.exists(stt_model):
            return

        stt_language = self.config.get("stt_language", "es")
        stt_initial_prompt = self.config.get("stt_initial_prompt", "")

        cmd = [
            self.server_bin,
            "-m", stt_model,
            "-t", str(self.threads),
            "-sns",
            "--host", self.host,
            "--port", str(self.port),
            "--public", self.public_dir,
        ]
        if stt_language and stt_language.lower() != "auto":
            cmd.extend(["-l", stt_language])
        if stt_initial_prompt:
            cmd.extend(["--prompt", stt_initial_prompt])

        try:
            with _step_timer(f"Arranque whisper-server ({os.path.basename(stt_model)})"):
                self.server_proc = subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    env=entorno_whisper(self.server_bin),
                )
                health_url = f"http://{self.host}:{self.port}/health"
                deadline = time.time() + self.startup_timeout
                while time.time() < deadline:
                    if self.server_proc.poll() is not None:
                        break
                    try:
                        if requests.get(health_url, timeout=0.5).ok:
                            self.server_ready = True
                            break
                    except requests.exceptions.RequestException:
                        pass
                    time.sleep(0.3)
        except Exception as e:
            print(f"[STT] No se pudo iniciar whisper-server: {e}", flush=True)
            self.server_proc = None

        if self.server_ready:
            print(
                f"[STT] whisper-server listo en {self.host}:{self.port} -- "
                f"modelo cargado una sola vez para toda la sesión.",
                flush=True,
            )
        else:
            print("[STT] whisper-server no respondió a tiempo -- usando whisper-cli por turno.", flush=True)
            self.stop_server()

    def stop_server(self):
        """Detiene limpiamente el proceso de whisper-server si está activo."""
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

    def transcribe(self, filename, prompt_override=None):
        """Transcribe un archivo de audio usando whisper-server o fallback a whisper-cli."""
        print("Transcribing...", flush=True)
        stt_model = self.config.get("stt_model", str(REPO_ROOT / "whisper.cpp/models/ggml-base.bin"))
        stt_language = self.config.get("stt_language", "es")

        if not os.path.exists(stt_model):
            print(f"[STT ERROR] Model not found at '{stt_model}'.", flush=True)
            return ""

        stt_initial_prompt = (
            prompt_override if prompt_override is not None
            else self.config.get("stt_initial_prompt", "")
        )

        if self.server_ready:
            transcription = self._transcribe_via_server(filename, stt_language, stt_initial_prompt)
            if transcription is not None:
                print(f"Heard: '{transcription}'", flush=True)
                return transcription.strip()
            print("[STT] whisper-server no respondió, usando whisper-cli para el resto de la sesión.", flush=True)
            self.server_ready = False

        # Fallback a whisper-cli
        try:
            cmd = [
                self.cli_bin, "-m", stt_model, "-t", str(self.threads), "-f", filename,
                "-sns",
            ]
            if stt_language and stt_language.lower() != "auto":
                cmd.extend(["-l", stt_language])
            if stt_initial_prompt:
                cmd.extend(["--prompt", stt_initial_prompt])
            with _step_timer(f"Transcripción, whisper-cli ({os.path.basename(stt_model)})"):
                result = subprocess.run(cmd, capture_output=True, text=True, env=entorno_whisper(self.cli_bin))
            transcription_lines = result.stdout.strip().split('\n')
            if transcription_lines and transcription_lines[-1].strip():
                last_line = transcription_lines[-1].strip()
                if ']' in last_line:
                    transcription = last_line.split("]")[1].strip()
                else:
                    transcription = last_line
            else:
                transcription = ""
            print(f"Heard: '{transcription}'", flush=True)
            return transcription.strip()
        except Exception as e:
            print(f"Transcription Error: {e}")
            return ""

    def _transcribe_via_server(self, filename, stt_language, stt_initial_prompt):
        """POST a whisper-server /inference."""
        url = f"http://{self.host}:{self.port}/inference"
        data = {"response_format": "json"}
        if stt_language and stt_language.lower() != "auto":
            data["language"] = stt_language
        if stt_initial_prompt:
            data["prompt"] = stt_initial_prompt
        try:
            with _step_timer("Transcripción, whisper-server (modelo ya cargado)"):
                with open(filename, "rb") as f:
                    resp = requests.post(url, files={"file": f}, data=data, timeout=30)
                resp.raise_for_status()
                return resp.json().get("text", "")
        except Exception as e:
            print(f"[STT] Error consultando whisper-server: {e}", flush=True)
            return None

    @staticmethod
    def is_junk_transcription(text):
        """Filtra alucinaciones comunes de whisper.cpp y artefactos no verbales."""
        import unicodedata
        stripped = text.strip()
        if not stripped:
            return True
        if re.fullmatch(r"[\[\(].*[\]\)]?", stripped):
            return True
        if re.fullmatch(r"[\.,;:!\?¿¡\-_~\"']+", stripped):
            return True
        alnum = re.sub(r"[^\w]", "", stripped, flags=re.UNICODE)
        normalized = unicodedata.normalize("NFKD", alnum.lower())
        normalized = "".join(c for c in normalized if not unicodedata.combining(c))
        if normalized in WHISPER_HALLUCINATIONS:
            return True
        if normalized in {"si", "no", "ok"}:
            return False
        return len(alnum) < 3
