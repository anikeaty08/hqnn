#!/usr/bin/env bash
# Full-model training on one throwaway EC2 instance (CPU: an 8-qubit statevector is cheap to simulate).
#
#   1-2. scripts/train_full.sh: set-up selection, then the 5-member quantum ensemble and its
#        classical twin, both promoted (sized for 32 vCPU / 64 GB here: 4 set-ups and 5 members at once)
#   3. the registry, logs and the selection report are uploaded; the instance then powers off
#
# Inputs (environment): CODE_URL, DATA_URL (presigned GETs), LOG_URL, RESULT_URL (presigned PUTs).
# The instance has no AWS role: everything moves through those four URLs.
set -uo pipefail
shutdown -h +720 "hqnn training: 12 hour cap" || true   # hard stop, whatever happens below

mkdir -p /w/logs && cd /w
exec > >(tee -a /w/logs/run.log) 2>&1
push_log() { curl -s -X PUT -H "Content-Type: text/plain" --upload-file /w/logs/run.log "$LOG_URL" >/dev/null || true; }
( while true; do sleep 60; tail -c 900000 /w/logs/run.log > /w/logs/tail.log; curl -s -X PUT -H "Content-Type: text/plain" --upload-file /w/logs/tail.log "$LOG_URL" >/dev/null; done ) &
step() { echo; echo "=== $(date -u +%H:%M:%S) $*"; }
fail() { step "FAILED: $*"; push_log; tar czf /w/result.tgz -C /w/backend logs models training 2>/dev/null; curl -s -X PUT --upload-file /w/result.tgz "$RESULT_URL"; shutdown -h now; exit 1; }

step "setup ($(nproc) vCPU, $(free -g | awk '/Mem/{print $2}') GB)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq libxrender1 libxext6 >/dev/null || fail "apt"
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh >/dev/null || fail "uv"
curl -sf "$CODE_URL" | tar xz || fail "code download"
cd /w/backend && mkdir -p data logs && (curl -sf "$DATA_URL" | tar xz -C data) || fail "data download"
uv venv -q -p 3.12 .venv && . .venv/bin/activate || fail "venv"
uv pip install -q torch --index-url https://download.pytorch.org/whl/cpu || fail "torch"
uv pip install -q -e ".[ml]" "rdkit>=2024.3" || fail "deps"
python -c "import torch, pennylane, numpy; print('torch', torch.__version__, 'pennylane', pennylane.__version__)"
export PYTHONUNBUFFERED=1 HQNN_CODE_COMMIT="${HQNN_CODE_COMMIT:-unknown}"
step "training (scripts/train_full.sh)"
REGISTRY=models WORK=training PARALLEL=4 JOBS=5 bash scripts/train_full.sh || fail "training"

step "upload"
cp /w/logs/run.log logs/run.log
tar czf /w/result.tgz logs models training/selection training/selection.json training/logs || fail "tar"
curl -sf -X PUT --upload-file /w/result.tgz "$RESULT_URL" || fail "upload"
step "done"
push_log
shutdown -h now
