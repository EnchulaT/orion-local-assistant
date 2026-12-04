#!/usr/bin/env bash
# Empaqueta episodios para separarlos en Kaggle (separar_kaggle.ipynb): FLAC dentro de un zip,
# para que Kaggle no toque los nombres. Sin argumentos, los episodios que aún no están separados.
# Uso: bash voz_bmo/empaquetar_kaggle.sh ["Temporada 10 - 2" "Tierras lejanas" ...]
set -euo pipefail
cd "$(dirname "$0")"
SALIDA=datos/subir_kaggle
rm -rf "$SALIDA" && mkdir -p "$SALIDA/episodios"
for f in episodios/*; do
  nombre=$(basename "$f"); base="${nombre%.*}"
  if [ $# -gt 0 ]; then
    ok=0; for filtro in "$@"; do [[ "$nombre" == *"$filtro"* ]] && ok=1; done
    [ $ok = 1 ] || continue
  elif ls datos/episodios_limpio/"$base".* >/dev/null 2>&1; then
    continue
  fi
  echo "-> $nombre"
  ffmpeg -v error -i "$f" -c:a flac "$SALIDA/episodios/$base.flac"
done
(cd "$SALIDA/episodios" && zip -q -0 ../episodios.zip ./*.flac)
rm -rf "$SALIDA/episodios"
ls -lh "$SALIDA/episodios.zip"
