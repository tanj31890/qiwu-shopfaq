#!/usr/bin/env bash
set -euo pipefail
umask 077
root="$HOME/shopfaq107"
stage="$(cd -- "$(dirname -- "$0")" && pwd)"
work="$root/release/v169/work"
python="$root/release/v149/.venv/bin/python"
base="$root/model-snapshots/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
parent="$root/runs/v169-conversation-fit"
out="$root/runs/v169-targeted-fit"
data="$stage/dataset"
expected_parent=7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662
lease="${SLURM_JOB_END_TIME:?Use the assigned 107 training session}"
[[ "$lease" =~ ^[0-9]+$ ]]
(( lease - $(date +%s) > 300 ))
gpu=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits)
[[ "$gpu" != *$'\n'* && "$gpu" =~ A100[^,]*,[[:blank:]]*([0-9]+)$ ]]
(( BASH_REMATCH[1] >= 76000 ))
[[ -z $(nvidia-smi --query-compute-apps=pid --format=csv,noheader) ]]
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$out"
exec 9>"$out/launch.lock"
flock -n 9
(cd "$stage" && sha256sum -c INPUTS.sha256)
printf '%s  %s
' "$expected_parent" "$parent/selected.pt" | sha256sum -c -
plan=$(sha256sum "$stage/launch_continuation107.sh" "$stage/INPUTS.sha256" "$work/v169-training/train_entry.py" | awk '{print $1}' | sha256sum | awk '{print $1}')
if [[ -e "$out/recipe.sha256" ]]; then
    [[ $(<"$out/recipe.sha256") == "$plan" ]]
else
    [[ ! -e "$out/latest.pt" && ! -e "$out/previous.pt" ]]
    printf '%s\n' "$plan" > "$out/recipe.partial"
    mv "$out/recipe.partial" "$out/recipe.sha256"
fi
if [[ -s "$out/training.json" && -s "$out/selected.pt" ]]; then exit 0; fi
resume=()
if [[ -e "$out/latest.pt" || -e "$out/previous.pt" ]]; then resume=(--resume); fi
remaining=$((lease - $(date +%s) - 120))
(( remaining > 180 ))
printf 'A100 continuation plan %s, 2226 train / 432 dev, 280 steps, GPU %s\n' "$plan" "$gpu"
timeout --signal=TERM --kill-after=90 "$remaining" "$python" -B -u "$work/v169-training/train_entry.py" train \
    --base "$base" --data "$data" --out "$out" --init "$parent/selected.pt" --device cuda \
    --rank 32 --length 256 --batch 24 --microbatch 12 --epochs 4 --max-updates 280 --lr 5e-6 --seed 160 \
    --negatives 8 --eval-every 280 --eval-batch 4 --checkpoint-every 20 --threads 2 "${resume[@]}"
