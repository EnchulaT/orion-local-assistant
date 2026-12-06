#!/usr/bin/env bash
# Escuchar la misma frase del examen en cada variante (Piper actual y clonadores Qwen), y muestras del
# corpus sintético aceptado.
#   bash voz_bmo/sinteticas/escuchar.sh            # frase 03 («Abriendo YouTube en la tele»)
#   bash voz_bmo/sinteticas/escuchar.sh 09 37      # otras frases (número de línea de voz_bmo/examen_frases.txt)
#   bash voz_bmo/sinteticas/escuchar.sh corpus [carpeta]   # 8 clips al azar del corpus sintético aceptado
set -uo pipefail
cd "$(dirname "$0")/../.."
M=models/voces_prueba
if [ "${1:-}" = corpus ]; then
  d=${2:-voz_bmo/datos/sinteticas}
  # progreso.json se va escribiendo mientras genera (metadata.csv solo al final)
  python3 -c "import json,sys; [print(k+'|'+v['texto']) for k,v in json.load(open(sys.argv[1])).items() if v.get('ok')]" \
    "$d/progreso.json" | shuf -n 8 | while IFS='|' read -r f texto; do
    echo "» $texto"; aplay -q "$d/wavs/$f"; sleep 0.4
  done
  exit
fi
for n in "${@:-03}"; do
  echo "=== Frase $n: «$(sed -n "$((10#$n))p" voz_bmo/examen_frases.txt)»"
  for v in "$M"/examen_*/bmo-ep1877-mel0.454 "$M"/sinteticas_*/qwen-*; do
    [ -f "$v/$n.wav" ] || continue
    echo "  $(basename "$v")"; aplay -q "$v/$n.wav"; sleep 0.5
  done
done
