"""Qwen3-TTS (llama.cpp) clonando a BMO, para generar datos sintéticos.

Usa un `llama-server` persistente con el endpoint `/tts` (cargar el modelo en cada frase con
`llama-tts` cuesta varios segundos). La referencia va en cada petición con su transcripción
(modo ICL: clona más de cerca; necesita ≤ 30 s de audio).

    from voz_bmo.sinteticas import qwen
    qwen.sintetizar("¡Hola, soy Bimo!", Path("hola.wav"), ref_wav, ref_texto, modelo, mmproj)
"""
import atexit
import base64
import subprocess
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[2]
SERVIDOR = RAIZ / "llama.cpp" / "build" / "bin" / "llama-server"
QWEN = RAIZ / "models" / "tts" / "qwen3"
MODELO = QWEN / "Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf"
# Convertido en casa con el codificador de referencia (convert_hf_to_gguf.py --mmproj desde
# Qwen/Qwen3-TTS-12Hz-1.7B-Base): el de ggml-org no lo trae y sin él la transcripción de la referencia
# no sirve (clona solo con la huella del hablante; parecido 0,58 → 0,76 con la misma referencia real).
MMPROJ = QWEN / "mmproj-Qwen3-TTS-1.7B-Base-Q8_0-ref.gguf"
MMPROJ_HUELLA = QWEN / "mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf"
MODELO_Q8 = QWEN / "Qwen3-TTS-1.7B-Base-Q8_0.gguf"
PUERTO = 8190
TIMEOUT_S = 300


class ServidorQwen:
    """Un llama-server con un modelo TTS cargado. Se reinicia si cambian modelo o mmproj."""

    def __init__(self, modelo=MODELO, mmproj=MMPROJ, puerto=PUERTO, hilos=8):
        self.modelo, self.mmproj, self.puerto, self.hilos = Path(modelo), Path(mmproj), puerto, hilos
        self.proc = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.puerto}"

    def iniciar(self):
        if self.proc and self.proc.poll() is None:
            return
        try:      # otro proceso ya usa el puerto: hablaríamos con SU modelo sin saberlo
            requests.get(f"{self.url}/health", timeout=1)
            raise RuntimeError(f"El puerto {self.puerto} ya está ocupado por otro servidor: usa otro (--puerto)")
        except requests.ConnectionError:
            pass
        self.log = open(RAIZ / "logs" / f"qwen_tts_{self.puerto}.log", "w")
        self.proc = subprocess.Popen(
            [str(SERVIDOR), "-m", str(self.modelo), "--mmproj", str(self.mmproj), "--port", str(self.puerto),
             "--host", "127.0.0.1", "-t", str(self.hilos), "-ngl", "0", "--no-mmproj-offload"],
            stdout=self.log, stderr=subprocess.STDOUT)
        atexit.register(self.detener)
        limite = time.time() + 180
        while time.time() < limite:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server terminó al arrancar (mira {self.log.name})")
            try:
                if requests.get(f"{self.url}/health", timeout=2).status_code == 200:
                    return
            except requests.RequestException:
                pass
            time.sleep(1)
        raise RuntimeError("llama-server no respondió en 3 min")

    def detener(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def tts(self, texto, salida, ref_wav, ref_texto, semilla=-1, temperatura=None):
        """Escribe `salida` (.wav). True si salió audio."""
        self.iniciar()
        datos = {"input": texto, "lang": "es", "speaker_ref_text": ref_texto, "seed": semilla,
                 "speaker_ref_b64": base64.b64encode(Path(ref_wav).read_bytes()).decode()}
        if temperatura is not None:
            datos["temperature"] = temperatura
        try:
            r = requests.post(f"{self.url}/tts", json=datos, timeout=TIMEOUT_S)
        except requests.RequestException as e:
            print(f"[qwen] {e}", flush=True)
            return False
        if r.status_code != 200 or len(r.content) < 1000:
            print(f"[qwen] HTTP {r.status_code}: {r.text[:200]}", flush=True)
            return False
        Path(salida).parent.mkdir(parents=True, exist_ok=True)
        Path(salida).write_bytes(r.content)
        return True


_servidor = None


def sintetizar(texto, salida, ref_wav, ref_texto, modelo=MODELO, mmproj=MMPROJ):
    """Sintetiza `texto` en `salida` clonando la voz de `ref_wav`. False si falla o no salió archivo."""
    global _servidor
    if _servidor is None or (_servidor.modelo, _servidor.mmproj) != (Path(modelo), Path(mmproj)):
        if _servidor:
            _servidor.detener()
        _servidor = ServidorQwen(modelo, mmproj)
    return _servidor.tts(texto, salida, ref_wav, ref_texto) and Path(salida).exists()


def detener():
    global _servidor
    if _servidor:
        _servidor.detener()
        _servidor = None
