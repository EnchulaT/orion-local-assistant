#!/bin/bash
set -euo pipefail

# Resuelve el symlink (ej. ~/.local/bin/bmo) hasta la ruta real del script,
# para que BASE_DIR sea siempre la carpeta del repo, sin importar desde dónde
# se invoque.
SOURCE="${BASH_SOURCE[0]}"
while [ -L "$SOURCE" ]; do
  DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
BASE_DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)"

cd "$BASE_DIR"
# PortAudio sin cliente JACK (cortaba el audio de las demás apps; ver audio/__init__.py).
export PIPEWIRE_NOJACK=1
source venv/bin/activate

# Guarda la salida de cada ejecución en logs/ (ignorado por git: contiene lo que dices),
# además de mostrarla en la terminal.
mkdir -p logs
LOG="logs/bmo-$(date +%Y%m%d-%H%M%S)-$$.log"
export PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
umask 077
echo "[LOG] Guardando la salida en $LOG"
exec > >(python -m core.registro_sesion "$LOG" --consola) 2>&1

# Ollama: si no está corriendo, lo arranca con Vulkan en la Iris Xe. Procesa el prompt nuevo ~3,5×
# más rápido que la CPU (resumen de search_web: primera frase en 3,6–5,9 s frente a 7,1–9,5 s); genera
# algo más lento (~11 frente a ~15 tok/s), que igual va más rápido que la voz.
# BMO_OLLAMA_VULKAN=0 ./start_agent.sh lo arranca en CPU. Su salida va a logs/ollama.log.
if [ "$(python -c 'from core.config import load_config; print(load_config()["llm_backend"])')" = "llamacpp" ]; then
  exec python agent.py
fi
OLLAMA_URL="http://127.0.0.1:11434"
if ! curl -s -m 1 "$OLLAMA_URL/api/version" >/dev/null; then
  if [ "${BMO_OLLAMA_VULKAN:-1}" = "1" ]; then
    export OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1
  fi
  echo "[OLLAMA] Arrancando ollama serve (Vulkan: ${BMO_OLLAMA_VULKAN:-1}); salida en el registro de Ollama de esta sesión"
  nohup ollama serve > >(nohup python -m core.registro_sesion "${LOG/bmo-/ollama-}" >/dev/null) 2>&1 &
  for _ in $(seq 30); do
    curl -s -m 1 "$OLLAMA_URL/api/version" >/dev/null && break
    sleep 0.5
  done
else
  PID_OLLAMA="$(pgrep -fo '^ollama serve' || true)"
  if [ -n "$PID_OLLAMA" ] && [ -r "/proc/$PID_OLLAMA/environ" ] \
     && ! tr '\0' '\n' < "/proc/$PID_OLLAMA/environ" | grep -q '^OLLAMA_VULKAN=1$'; then
    echo "[OLLAMA] Ya corre, pero sin Vulkan. Para usarlo: pkill -f 'ollama serve' y vuelve a arrancar BMO."
  fi
fi

exec python agent.py
