#!/usr/bin/env bash
# Instala BMO en Linux (x86_64). Se puede volver a correr: lo que ya está, lo salta.
#
#   ./instalar.sh                 # todo
#   ./instalar.sh --sin-sistema   # sin paquetes del sistema (si ya los instalaste a mano)
#
# Pasos: paquetes del sistema (pide sudo y confirma antes) → entorno de Python (venv/) →
# modelos (scripts/descargar_modelos.sh) → modelos de Ollama →
# acceso directo en el menú de aplicaciones.
# Probado en Arch Linux (Omarchy, Hyprland). Debian/Ubuntu y Fedora: lista de paquetes sin probar.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
RAIZ="$(pwd)"

SISTEMA=1; VULKAN=auto
for a in "$@"; do
    case "$a" in
        --sin-sistema) SISTEMA=0 ;;
        --cpu) VULKAN=0 ;;
        -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
        *) echo "Opción desconocida: $a"; sed -n '2,11p' "$0"; exit 1 ;;
    esac
done

paso() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
aviso() { printf '\033[1;33m[!] %s\033[0m\n' "$*"; }

# --- 1. Paquetes del sistema ----------------------------------------------------------------
# Python con tkinter y venv, compilador + cmake, ffmpeg y aplay (audio), PortAudio
# (micrófono), Vulkan + glslc, GTK3 + WebKit2 4.1 + PyGObject
# (la cara de BMO, con el Python del sistema) y pactl (cancelación de eco).
if [[ $SISTEMA == 1 ]]; then
    paso "Paquetes del sistema"
    if command -v pacman >/dev/null; then
        CMD=(sudo pacman -S --needed python python-pip tk git cmake base-devel curl ffmpeg alsa-utils
             portaudio libpulse vulkan-headers vulkan-icd-loader shaderc gtk3 webkit2gtk-4.1 python-gobject)
    elif command -v apt-get >/dev/null; then
        CMD=(sudo apt-get install -y python3 python3-venv python3-pip python3-tk git cmake build-essential
             curl ffmpeg alsa-utils libportaudio2 pulseaudio-utils libvulkan-dev glslc
             gir1.2-gtk-3.0 gir1.2-webkit2-4.1 python3-gi)
    elif command -v dnf >/dev/null; then
        CMD=(sudo dnf install -y python3 python3-pip python3-tkinter git cmake gcc-c++ curl ffmpeg-free
             alsa-utils portaudio pulseaudio-utils vulkan-headers vulkan-loader-devel glslc
             gtk3 webkit2gtk4.1 python3-gobject)
    else
        CMD=()
        aviso "No reconozco tu gestor de paquetes. Instala a mano lo equivalente a la lista de arriba y corre ./instalar.sh --sin-sistema"
    fi
    if [[ ${#CMD[@]} -gt 0 ]]; then
        echo "Voy a correr:"; echo "  ${CMD[*]}"
        read -r -p "¿Sigo? [S/n] " r || r=n
        if [[ ! "$r" =~ ^[Nn] ]]; then
            [[ ${CMD[1]} == apt-get ]] && sudo apt-get update
            "${CMD[@]}"
        fi
    fi
fi

# --- 2. Entorno de Python -------------------------------------------------------------------
paso "Entorno de Python (venv/)"
[[ -x venv/bin/python ]] || python3 -m venv venv
venv/bin/pip install -q --upgrade pip
venv/bin/pip install -q -r requirements.txt -r requirements-dev.txt
venv/bin/python -c "import tkinter, sounddevice, onnxruntime, sherpa_onnx, piper" \
    && echo "[OK] Paquetes de Python listos."

# --- 4. Modelos ------------------------------------------------------------------------------
paso "Modelos (VAD, fin de turno, STT, voz)"
bash scripts/descargar_modelos.sh

# --- 5. Ollama ----------------------------------------------------------------------------
paso "Ollama (el cerebro)"
LLM=$(venv/bin/python -c "from core.config import load_config; c = load_config(); print(c['text_model'])")
TEXTO="$LLM"
if ! command -v ollama >/dev/null; then
    aviso "Falta Ollama. Instálalo (Arch: sudo pacman -S ollama-vulkan | otras: https://ollama.com/download)"
    aviso "y luego: ollama pull $TEXTO"
else
    if ! curl -s -m 2 http://127.0.0.1:11434/api/version >/dev/null; then
        (nohup ollama serve >/dev/null 2>&1 &) ; sleep 3
    fi
    ollama pull "$TEXTO"
fi

# --- 6. Acceso directo y configuración local -----------------------------------------------
paso "Acceso directo"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/bmo.desktop" <<E
[Desktop Entry]
Type=Application
Name=Asistente
Comment=Asistente de voz local
Exec=$RAIZ/start_agent.sh
Path=$RAIZ
Icon=audio-input-microphone
Terminal=true
Categories=Utility;
E
echo "[OK] El asistente aparece en el menú de aplicaciones."
[[ -f config.local.json ]] || echo '{}' > config.local.json

paso "Comprobación"
venv/bin/python check_tools.py "qué hora es" | tail -2
venv/bin/python -m pytest tests -q 2>&1 | tail -1

cat <<E

Listo. Para hablar con el asistente:   ./start_agent.sh
  - Despiértalo diciendo «BMO» (o con el atajo SUPER+ALT+B).
  - Lo de tu máquina (micrófono, IP de la TV...) va en config.local.json (ver README).
E
