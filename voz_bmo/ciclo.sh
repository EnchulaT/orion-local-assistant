#!/usr/bin/env bash
# Ciclo completo de la voz de BMO: episodios → dataset → Kaggle → examen.
#
#   bash voz_bmo/ciclo.sh separar [filtro]   # quita la música en Kaggle (GPU): sube, corre, baja (~30 min)
#   bash voz_bmo/ciclo.sh separar-local [f]  # lo mismo en la CPU de casa (~2,5× la duración)
#   bash voz_bmo/ciclo.sh extraer [filtro]   # frases de BMO de los episodios separados
#   bash voz_bmo/ciclo.sh autorevisar [pref] # hereda la revisión de episodios ya revisados en otra versión
#   bash voz_bmo/ciclo.sh revisar [pref]     # oír a mano las dudosas (la única etapa interactiva)
#   bash voz_bmo/ciclo.sh exportar           # dataset_bmo.zip
#   bash voz_bmo/ciclo.sh entrenar           # kaggle.sh subir + lanzar
#   bash voz_bmo/ciclo.sh evaluar            # espera a que acabe el entrenamiento, baja las voces y las examina
#
#   bash voz_bmo/ciclo.sh todo [filtro]      # separar → extraer → autorevisar → revisar (se detiene ahí)
#   bash voz_bmo/ciclo.sh seguir             # exportar → entrenar → evaluar
#
# Los episodios van en voz_bmo/episodios/ (fuera de git), un archivo de audio por episodio con la
# pista en español latino (de un .mkv/.mka con varias pistas: ffmpeg -map 0:a:N -c:a copy x.m4a).
set -euo pipefail
ESTE="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
cd "$(dirname "$0")"
RAIZ=$(cd .. && pwd)
PY="$RAIZ/venv/bin/python"
K=.venv-kaggle/bin/kaggle
USUARIO=${KAGGLE_USERNAME:-$($K kernels list --mine --csv 2>/dev/null | sed -n 2p | cut -d/ -f1)}

uso() { sed -n "2,17p" "$ESTE"; exit 1; }

separar() {
  # Sube los episodios aún no separados como dataset privado «bmo-episodios», corre
  # separar_kaggle.ipynb en una T4 y baja los .flac de voz a datos/episodios_limpio/.
  local filtro=${1:-} dir
  [ -n "$USUARIO" ] || { echo "No sé tu usuario de Kaggle (¿token en ~/.kaggle?)" >&2; exit 1; }
  dir=datos/subir_kaggle_ep; rm -rf "$dir"; mkdir -p "$dir/ep" datos/episodios_limpio
  local n=0
  for f in episodios/*; do
    [ -f "$f" ] || continue
    local base; base=$(basename "${f%.*}")
    [ -n "$filtro" ] && [[ "$f" != *"$filtro"* ]] && continue
    ls datos/episodios_limpio/"$base".* >/dev/null 2>&1 && continue
    ln "$f" "$dir/ep/"; n=$((n + 1))
  done
  [ $n -gt 0 ] || { echo "Nada que separar."; return; }
  (cd "$dir/ep" && zip -q -0 ../episodios.zip ./*) && rm -rf "$dir/ep"
  printf '{"id": "%s/bmo-episodios", "title": "bmo-episodios", "licenses": [{"name": "other"}]}\n' \
    "$USUARIO" > "$dir/dataset-metadata.json"
  if $K datasets status "$USUARIO/bmo-episodios" >/dev/null 2>&1; then
    $K datasets version -p "$dir" -m "episodios $(date +%F)"
  else
    $K datasets create -p "$dir"          # privado por defecto
  fi
  until [ "$($K datasets status "$USUARIO/bmo-episodios" 2>/dev/null)" = ready ]; do sleep 20; done
  local k; k=$(mktemp -d); cp separar_kaggle.ipynb "$k/"
  cat > "$k/kernel-metadata.json" <<E
{"id": "$USUARIO/separar-kaggle", "title": "separar_kaggle", "code_file": "separar_kaggle.ipynb",
 "language": "python", "kernel_type": "notebook", "is_private": true,
 "enable_gpu": true, "enable_internet": true, "machine_shape": "NvidiaTeslaT4",
 "dataset_sources": ["$USUARIO/bmo-episodios"], "kernel_sources": [], "competition_sources": []}
E
  $K kernels push -p "$k"; rm -rf "$k" "$dir"
  esperar_kernel "$USUARIO/separar-kaggle"
  local sal=datos/_bajando_separados; rm -rf "$sal"; mkdir -p "$sal"
  $K kernels output "$USUARIO/separar-kaggle" -p "$sal" --file-pattern '.*\.flac$' -o
  find "$sal" -name '*.flac' -exec mv -n {} datos/episodios_limpio/ \;
  rm -rf "$sal"
  ls -la datos/episodios_limpio
}

esperar_kernel() {
  # Espera a que un cuaderno de Kaggle deje de correr; falla si no terminó bien.
  local estado
  while :; do
    estado=$($K kernels status "$1" 2>/dev/null || true)
    case "$estado" in
      *COMPLETE*) echo "$1: terminado"; return 0 ;;
      *ERROR*|*CANCEL*) echo "$1: $estado" >&2; return 1 ;;
    esac
    echo "$(date +%H:%M) $1 sigue corriendo..."; sleep 300
  done
}

separar_local() {
  .venv-separar/bin/python separar_voz.py --entrada episodios --salida datos/episodios_limpio ${1:+--solo "$1"}
}
extraer()     { "$PY" extraer_bmo.py ${1:+--solo "$1"}; }
autorevisar() { "$PY" heredar_revision.py --todos; }
revisar()     { "$PY" revisar.py ${1:+--solo "$1"}; }
exportar()    { "$PY" exportar.py; }
entrenar()    { bash kaggle.sh subir && bash kaggle.sh lanzar; }
evaluar() {
  esperar_kernel "$USUARIO/entrenar-kaggle"
  bash kaggle.sh bajar
  "$PY" examen.py datos/kaggle_salida/voces/ --length-scale 1.15 --salida datos/kaggle_salida/examen.md
}

etapa=${1:-}; shift || true
case "$etapa" in
  separar) separar "$@" ;;
  separar-local) separar_local "$@" ;;
  extraer|autorevisar|revisar|exportar|entrenar|evaluar) "$etapa" "$@" ;;
  todo) separar "$@"; extraer "$@"; autorevisar ep_; revisar ep_ ;;
  seguir) exportar; entrenar; evaluar ;;
  *) uso ;;
esac
