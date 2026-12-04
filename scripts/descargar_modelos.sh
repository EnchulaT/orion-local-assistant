#!/usr/bin/env bash
# Descarga los modelos que BMO necesita (fuera de git). Idempotente: lo que ya existe no se vuelve a bajar.
#
#   bash scripts/descargar_modelos.sh              # lo necesario (~2,9 GB)
#   bash scripts/descargar_modelos.sh --parakeet   # + STT alternativo Parakeet (~490 MB)
#   bash scripts/descargar_modelos.sh --voz        # + huella de voz (voz_bmo/: armar un dataset de voz)
#
# Lo necesario:
#   - Silero VAD (ONNX, ~2 MB) y Smart Turn v3.2 int8 (~8 MB): fin de turno.
#   - Nemotron 3.5 ASR streaming 560 ms int8 (sherpa-onnx, ~600 MB): STT mientras hablas.
#   - whisper large-v3-turbo (ggml, ~1,6 GB): STT de respaldo y de las confirmaciones.
#   - Voz de Piper es_MX-claude-high (~110 MB).
# Los modelos de Ollama (LLM y visión) los baja instalar.sh con `ollama pull`.
set -euo pipefail

cd "$(dirname "$0")/.."
PARAKEET=0; VOZ=0
for a in "$@"; do
    case "$a" in
        --parakeet) PARAKEET=1 ;;
        --voz) VOZ=1 ;;
        *) echo "Opción desconocida: $a"; sed -n '2,6p' "$0"; exit 1 ;;
    esac
done

descargar() {   # url destino
    local url="$1" destino="$2"
    if [[ -s "$destino" ]]; then
        echo "[OK] $destino ya existe."
        return
    fi
    mkdir -p "$(dirname "$destino")"
    echo "[DESCARGA] $destino"
    curl -fL --retry 3 --progress-bar -o "$destino.parcial" "$url"
    mv "$destino.parcial" "$destino"
}

descargar_tarball() {   # url carpeta (dentro de models/)
    local url="$1" carpeta="$2"
    if [[ -d "models/$carpeta" ]]; then
        echo "[OK] models/$carpeta ya existe."
        return
    fi
    mkdir -p models
    echo "[DESCARGA] models/$carpeta"
    curl -fL --retry 3 --progress-bar -o "models/$carpeta.tar.bz2.parcial" "$url"
    tar -xjf "models/$carpeta.tar.bz2.parcial" -C models
    rm -f "models/$carpeta.tar.bz2.parcial"
}

SHERPA=https://github.com/k2-fsa/sherpa-onnx/releases/download

# Fin de turno
descargar "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx" \
    models/silero_vad.onnx
descargar "https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx" \
    models/smart-turn-v3.onnx

# STT: Nemotron (en vivo) y whisper (respaldo)
descargar_tarball "$SHERPA/asr-models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11.tar.bz2" \
    "sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11"
descargar "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin" \
    whisper.cpp/models/ggml-large-v3-turbo.bin

# Voz (TTS)
VOCES=https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX/claude/high
descargar "$VOCES/es_MX-claude-high.onnx" piper/es_MX-claude-high.onnx
descargar "$VOCES/es_MX-claude-high.onnx.json" piper/es_MX-claude-high.onnx.json

if [[ $PARAKEET == 1 ]]; then
    descargar_tarball "$SHERPA/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2" \
        "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
fi
if [[ $VOZ == 1 ]]; then
    # Huella de voz (voz_bmo/extraer_bmo.py y calidad.py: elegir las frases de un personaje)
    descargar "$SHERPA/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx" \
        models/hablante/wespeaker_en_voxceleb_resnet34.onnx
fi
echo "[OK] Modelos listos."
