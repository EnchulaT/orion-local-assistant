#!/usr/bin/env bash
# Entrenar la voz de BMO en Kaggle desde la terminal (cuaderno voz_bmo/entrenar_kaggle.ipynb).
#
#   bash voz_bmo/kaggle.sh cuota    # horas de GPU usadas / disponibles esta semana (30 h)
#   bash voz_bmo/kaggle.sh subir    # dataset privado «voz-bmo»: dataset_bmo.zip + punto de partida (.ckpt)
#   bash voz_bmo/kaggle.sh lanzar   # sube el cuaderno y lo corre en segundo plano (2× T4, internet)
#   ETAPA=mezcla bash voz_bmo/kaggle.sh lanzar   # entrena con dataset_bmo_mezcla.zip (reales + sintéticas)
#   HORAS=6 bash voz_bmo/kaggle.sh lanzar         # tope de entrenamiento (por defecto 10,5 h)
#   bash voz_bmo/kaggle.sh estado   # en qué va
#   bash voz_bmo/kaggle.sh bajar    # voces exportadas (.onnx + prueba_*.wav) a voz_bmo/datos/kaggle_salida/
#   bash voz_bmo/kaggle.sh punto    # además el last.ckpt (~800 MB), para seguir entrenando otro día
#
# Requisitos: la CLI en voz_bmo/.venv-kaggle (python3 -m venv voz_bmo/.venv-kaggle &&
# voz_bmo/.venv-kaggle/bin/pip install kaggle six) y el token en ~/.kaggle (kaggle.com/settings → API).
# Punto de partida: BMO_BASE=ruta.ckpt, o el last.ckpt más reciente bajo voz_bmo/datos/; si no hay
# ninguno, el cuaderno parte de la voz es_MX-ald-medium.
set -euo pipefail
cd "$(dirname "$0")"
K=.venv-kaggle/bin/kaggle
DATOS=datos
USUARIO=${KAGGLE_USERNAME:-$($K kernels list --mine --csv 2>/dev/null | sed -n 2p | cut -d/ -f1)}
[ -n "$USUARIO" ] || { echo "No pude saber tu usuario de Kaggle (¿token en ~/.kaggle?)" >&2; exit 1; }
DATASET="$USUARIO/voz-bmo"
CUADERNO="$USUARIO/entrenar-kaggle"

case "${1:-}" in
cuota)
  .venv-kaggle/bin/python - <<'E'
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiGetAcceleratorQuotaStatisticsRequest
api = KaggleApi(); api.authenticate()
with api.build_kaggle_client() as k:
    r = k.kernels.kernels_api_client.get_accelerator_quota_statistics(ApiGetAcceleratorQuotaStatisticsRequest())
g = r.gpu_quota
seg = lambda d: d.total_seconds() if hasattr(d, 'total_seconds') else float(str(d).rstrip('s'))
usado, total = seg(g.time_used), seg(g.total_time_allowed)
print(f'GPU: {usado / 3600:.1f} h usadas de {total / 3600:.1f} h; se renueva {r.quota_refresh_time} (UTC)')
E
  ;;
subir)
  BASE=${BMO_BASE:-$(find "$DATOS" -name last.ckpt -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1 | cut -d' ' -f2-)}
  [ -f "$DATOS/dataset_bmo.zip" ] || { echo "Falta $DATOS/dataset_bmo.zip: corre voz_bmo/exportar.py" >&2; exit 1; }
  if [ -n "$BASE" ] && [ ! -f "$BASE" ]; then echo "No encuentro el punto de partida ($BASE)" >&2; exit 1; fi
  echo "Dataset: $DATOS/dataset_bmo.zip  |  punto de partida: ${BASE:-ninguno (el cuaderno parte de es_MX-ald-medium)}"
  DIR="$DATOS/subir_kaggle_voz"; rm -rf "$DIR"; mkdir -p "$DIR"
  ln "$DATOS/dataset_bmo.zip" "$DIR/dataset_bmo.zip"      # enlaces duros: no ocupan disco
  [ ! -f "$DATOS/dataset_bmo_mezcla.zip" ] || ln "$DATOS/dataset_bmo_mezcla.zip" "$DIR/"   # exportar.py --con-sinteticas
  [ -z "$BASE" ] || ln "$BASE" "$DIR/bmo_base.ckpt"
  printf '{"id": "%s", "title": "voz-bmo", "licenses": [{"name": "other"}]}\n' "$DATASET" > "$DIR/dataset-metadata.json"
  if $K datasets status "$DATASET" >/dev/null 2>&1; then
    $K datasets version -p "$DIR" -m "dataset + punto de partida $(date +%F)"
  else
    $K datasets create -p "$DIR"      # privado por defecto
  fi
  rm -rf "$DIR"
  ;;
lanzar)
  DIR=$(mktemp -d)
  ETAPA=${ETAPA:-real}
  case "$ETAPA" in real|mezcla) ;; *) echo "ETAPA debe ser real o mezcla" >&2; exit 1 ;; esac
  sed 's/ETAPA = \\"real\\"/ETAPA = \\"'"$ETAPA"'\\"/' entrenar_kaggle.ipynb > "$DIR/entrenar_kaggle.ipynb"
  grep -q "ETAPA = \\\\\"$ETAPA\\\\\"" "$DIR/entrenar_kaggle.ipynb" || { echo "No pude fijar ETAPA en el cuaderno" >&2; exit 1; }
  if [ -n "${HORAS:-}" ]; then
    seg=$(python3 -c "print(int(float('$HORAS') * 3600))")
    sed -i "s/MAX_TIEMPO_S = 10 \\* 3600 + 30 \\* 60/MAX_TIEMPO_S = $seg/" "$DIR/entrenar_kaggle.ipynb"
    grep -q "MAX_TIEMPO_S = $seg" "$DIR/entrenar_kaggle.ipynb" || { echo "No pude fijar HORAS en el cuaderno" >&2; exit 1; }
  fi
  echo "Etapa: $ETAPA, tope: ${HORAS:-10.5} h"
  cat > "$DIR/kernel-metadata.json" <<E
{"id": "$CUADERNO", "title": "entrenar_kaggle", "code_file": "entrenar_kaggle.ipynb",
 "language": "python", "kernel_type": "notebook", "is_private": true,
 "enable_gpu": true, "enable_internet": true, "machine_shape": "NvidiaTeslaT4",
 "dataset_sources": ["$DATASET"], "kernel_sources": [], "competition_sources": []}
E
  $K kernels push -p "$DIR"
  rm -rf "$DIR"
  echo "Corriendo en segundo plano. Mira el avance con: bash voz_bmo/kaggle.sh estado"
  ;;
estado)
  $K kernels status "$CUADERNO"
  ;;
bajar|punto)
  SAL="$DATOS/kaggle_salida"; mkdir -p "$SAL"
  PATRON='^(voces/.*|es_419-bmo-medium\.onnx.*)$'
  [ "$1" = punto ] && PATRON='^(voces/.*|es_419-bmo-medium\.onnx.*|.*last\.ckpt)$'
  $K kernels output "$CUADERNO" -p "$SAL" --file-pattern "$PATRON" -o
  ls -la "$SAL" "$SAL/voces" 2>/dev/null
  ;;
*)
  sed -n '2,13p' "$0"; exit 1
  ;;
esac
