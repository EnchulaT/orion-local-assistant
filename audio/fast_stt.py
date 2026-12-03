"""Extensión optimizada de WhisperSTT: decodificación rápida, ventana acotada y sesión HTTP persistente."""
import os
import re
import time
import subprocess

try:
    import requests
except ImportError:
    requests = None

from audio.stt_whisper import WhisperSTT, REPO_ROOT, _step_timer, entorno_whisper


class FastWhisperSTT(WhisperSTT):
    """WhisperSTT optimizado para baja latencia sin perder precisión en comandos cortos."""

    def __init__(self, config=None):
        super().__init__(config)
        self._session = requests.Session() if requests is not None else None
        self.beam_size = int(self.config.get("whisper_beam_size", 1))
        self.best_of = int(self.config.get("whisper_best_of", 1))
        self.no_fallback = bool(self.config.get("whisper_no_fallback", True))

        max_record_time = float(self.config.get("max_record_time", 15.0))
        default_ctx = min(1500, max(256, int(max_record_time * 50) + 32))
        self.audio_ctx = int(self.config.get("whisper_audio_ctx", default_ctx))

    def _build_decode_flags(self):
        flags = ["-nt", "-bs", str(self.beam_size), "-bo", str(self.best_of)]
        if self.no_fallback:
            flags.append("-nf")
        if 0 < self.audio_ctx < 1500:
            flags.extend(["-ac", str(self.audio_ctx)])
        return flags

    def start_server(self):
        """Levanta whisper-server con parámetros rápidos (greedy/acotado) y keep-alive."""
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
            *self._build_decode_flags(),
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
            print(
                f"[STT] whisper-server listo en {self.host}:{self.port} "
                f"(audio_ctx={self.audio_ctx}, bs={self.beam_size}) -- "
                f"modelo cargado una sola vez.",
                flush=True,
            )
        else:
            print("[STT] whisper-server no respondió a tiempo -- usando whisper-cli por turno.", flush=True)
            self.stop_server()

    def _transcribe_via_server(self, filename, stt_language, stt_initial_prompt):
        """POST reutilizando sesión HTTP persistente."""
        if self._session is None:
            return None
        url = f"http://{self.host}:{self.port}/inference"
        data = {"response_format": "json"}
        if stt_language and stt_language.lower() != "auto":
            data["language"] = stt_language
        if stt_initial_prompt:
            data["prompt"] = stt_initial_prompt
        try:
            with _step_timer("Transcripción, whisper-server (modelo ya cargado)"):
                with open(filename, "rb") as f:
                    resp = self._session.post(url, files={"file": f}, data=data, timeout=30)
                resp.raise_for_status()
                text = resp.json().get("text", "")
                return re.sub(r"\s+", " ", text).strip()
        except Exception as e:
            print(f"[STT] Error consultando whisper-server: {e}", flush=True)
            return None

    def transcribe(self, filename, prompt_override=None):
        """Transcribe vía whisper-server o fallback completo (multi-segmento) a whisper-cli."""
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

        try:
            cmd = [
                self.cli_bin, "-m", stt_model, "-t", str(self.threads), "-f", filename,
                "-sns", *self._build_decode_flags(),
            ]
            if stt_language and stt_language.lower() != "auto":
                cmd.extend(["-l", stt_language])
            if stt_initial_prompt:
                cmd.extend(["--prompt", stt_initial_prompt])
            with _step_timer(f"Transcripción, whisper-cli ({os.path.basename(stt_model)})"):
                result = subprocess.run(cmd, capture_output=True, text=True, env=entorno_whisper(self.cli_bin))

            segments = []
            for raw_line in result.stdout.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                if line.startswith("[") and "]" in line:
                    line = line.split("]", 1)[1].strip()
                if line:
                    segments.append(line)
            transcription = re.sub(r"\s+", " ", " ".join(segments)).strip()
            print(f"Heard: '{transcription}'", flush=True)
            return transcription
        except Exception as e:
            print(f"Transcription Error: {e}")
            return ""
