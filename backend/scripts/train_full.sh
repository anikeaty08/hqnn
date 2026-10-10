#!/usr/bin/env bash
# Train the full production model: run from backend/ with the `ml` extra installed.
#
#   1. selection: four candidate set-ups, one member each, on the same split; the winner is the best
#      mean relative gain over `base` on the validation split (scripts/select_config.py)
#   2. final: the winner as a 5-member quantum ensemble ("hqnn") and its parameter-matched classical
#      twin ("hqnn-classical"), members trained in parallel processes, then both promoted
#
# Environment (defaults suit a 12-thread, 8 GB machine; one training process peaks at ~2.2 GB):
#   REGISTRY    where the final models go   (default .data/storage/models, which the API serves)
#   WORK        selection runs, checkpoints and logs  (default results/training)
#   PARALLEL    set-ups trained at once in selection  (default 3)
#   JOBS        ensemble members trained at once      (default 3)
#   EXTRA       extra arguments for every `train` call (e.g. "--synthetic --epochs 2" for a smoke test)
set -uo pipefail
REGISTRY=${REGISTRY:-.data/storage/models}
WORK=${WORK:-results/training}
PARALLEL=${PARALLEL:-3}
JOBS=${JOBS:-3}
EXTRA=${EXTRA:-}
CPUS=$(nproc)
mkdir -p "$WORK/logs" "$REGISTRY"
export PYTHONUNBUFFERED=1
step() { echo; echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
die() { step "FAILED: $*"; exit 1; }

declare -A SETUPS=(
  [base]="--feature-map angle --layers 2 --task-weighting uniform"
  [sqrtw]="--feature-map angle --layers 2 --task-weighting inv_sqrt"
  [reupload]="--feature-map reupload --layers 2 --task-weighting inv_sqrt"
  [deep]="--feature-map angle --layers 4 --task-weighting inv_sqrt"
  # the first four overfit after ~5 epochs (weight decay 1e-5, dropout 0.1, constant lr): regularised variants
  [deep_reg]="--feature-map angle --layers 4 --task-weighting inv_sqrt --dropout 0.3 --weight-decay 1e-2 --lr-schedule plateau"
  [sqrtw_reg]="--feature-map angle --layers 2 --task-weighting inv_sqrt --dropout 0.3 --weight-decay 1e-2 --lr-schedule plateau"
)

step "selection: ${#SETUPS[@]} set-ups x 1 member, $PARALLEL at a time, $((CPUS / PARALLEL)) threads each"
for name in base sqrtw reupload deep deep_reg sqrtw_reg; do
  if ls "$WORK/selection/$name/hqnn"/v*/metrics.json >/dev/null 2>&1; then
    echo "--- $name: already trained, reusing"; continue
  fi
  while [ "$(jobs -rp | wc -l)" -ge "$PARALLEL" ]; do wait -n; done
  echo "--- $name: start (${SETUPS[$name]})"
  OMP_NUM_THREADS=$((CPUS / PARALLEL)) python -m app.ml.cli train --registry "$WORK/selection/$name" --name hqnn \
    --members 1 --checkpoint-dir "$WORK/checkpoints/selection_$name" ${SETUPS[$name]} $EXTRA > "$WORK/logs/selection_$name.log" 2>&1 &
done
wait
for name in base sqrtw reupload deep deep_reg sqrtw_reg; do
  ls "$WORK/selection/$name/hqnn"/v*/metrics.json >/dev/null 2>&1 || die "selection run $name (see $WORK/logs/selection_$name.log)"
done
python scripts/select_config.py "$WORK/selection" base > "$WORK/selection.json" || die "selection"
cat "$WORK/selection.json"
WIN=$(python -c "import json; print(json.load(open('$WORK/selection.json'))['winner'])")
WIN_ARGS=${SETUPS[$WIN]}
step "winner: $WIN ($WIN_ARGS)"

for spec in "hqnn:" "hqnn-classical:--classical"; do
  name=${spec%%:*}; extra=${spec#*:}
  if ls "$REGISTRY/$name"/v*/card.json >/dev/null 2>&1; then
    echo "--- $name: a version already exists in $REGISTRY, skipping"; continue
  fi
  step "final $name: 5 members, $JOBS at a time"
  python -m app.ml.cli train --registry "$REGISTRY" --name "$name" $extra --members 5 --jobs "$JOBS" \
    --checkpoint-dir "$WORK/checkpoints/final" $WIN_ARGS $EXTRA > "$WORK/logs/final_$name.log" 2>&1 || die "$name (see $WORK/logs/final_$name.log)"
  tail -n 1 "$WORK/logs/final_$name.log"
  v=$(ls "$REGISTRY/$name" | grep '^v' | sort | tail -n 1)
  python -m app.ml.cli promote --registry "$REGISTRY" --name "$name" "$v"
done
step "done"
