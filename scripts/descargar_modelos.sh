#!/usr/bin/env bash
# Descarga los modelos de fin de turno a models/ (fuera de git). Idempotente: si el archivo ya
# existe no lo vuelve a bajar.
#
# Fuentes (verificadas el 2026-12-02):
#   - Silero VAD (ONNX, ~2 MB):
#     https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx
#   - Smart Turn v3.2, variante CPU int8 (ONNX, ~8 MB), repo pipecat-ai/smart-turn-v3:
#     https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx
#   - Parakeet TDT 0.6B v3 int8 para sherpa-onnx (~490 MB comprimido), releases asr-models:
#     https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
set -euo pipefail

cd "$(dirname "$0")/.."
DESTINO="models"
mkdir -p "$DESTINO"

descargar() {
    local url="$1" archivo="$2"
    if [[ -s "$DESTINO/$archivo" ]]; then
        echo "[OK] $DESTINO/$archivo ya existe; no se descarga."
        return
    fi
    echo "[DESCARGA] $archivo"
    curl -fsSL --retry 3 -o "$DESTINO/$archivo.parcial" "$url"
    mv "$DESTINO/$archivo.parcial" "$DESTINO/$archivo"
}

descargar "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx" \
    "silero_vad.onnx"
descargar "https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx" \
    "smart-turn-v3.onnx"
# Huella de voz (voz_bmo/extraer_bmo.py: elegir las frases de BMO en los episodios)
mkdir -p "$DESTINO/hablante"
descargar "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx" \
    "hablante/wespeaker_en_voxceleb_resnet34.onnx"

descargar_tarball() {
    local url="$1" carpeta="$2"
    if [[ -d "$DESTINO/$carpeta" ]]; then
        echo "[OK] $DESTINO/$carpeta ya existe; no se descarga."
        return
    fi
    echo "[DESCARGA] $carpeta"
    curl -fsSL --retry 3 -o "$DESTINO/$carpeta.tar.bz2.parcial" "$url"
    tar -xjf "$DESTINO/$carpeta.tar.bz2.parcial" -C "$DESTINO"
    rm -f "$DESTINO/$carpeta.tar.bz2.parcial"
}

descargar_tarball "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2" \
    "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
