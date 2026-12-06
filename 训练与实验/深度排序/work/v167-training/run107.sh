#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../v167-training"
if (( $# != 6 )); then
  echo 'Usage: run107.sh PYTHON BASE ADAPTER ABSOLUTE_RUN_DIR APPROVAL_JSON LEASE_END_EPOCH' >&2
  exit 2
fi
python=$1 base=$2 adapter=$3 out=$4 approval=$5 lease_end=$6
[[ "$out" == /* && "$python" == /* && "$base" == /* && "$adapter" == /* && "$approval" == /* ]]
[[ "$lease_end" =~ ^[1-9][0-9]{9,10}$ ]]
if [[ ${SLURM_JOB_END_TIME:-} =~ ^[1-9][0-9]{9,10}$ ]] && (( SLURM_JOB_END_TIME < lease_end )); then
    lease_end=$SLURM_JOB_END_TIME
fi
test -s "$approval"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
engine="$PWD/../v166-training"
data="$PWD/../v167-data/dataset"
plan=$("$python" -B plan.py --base "$base" --data "$data" --adapter "$adapter" --approval "$approval" --lease-end "$lease_end")
mkdir -p -- "$out"
exec 9>"$out/launch.lock"
flock -n 9
mapfile -t values < <("$python" -c 'import json,sys; x=json.loads(sys.argv[1]); print(x["config_sha256"]); print(x["authorized_seconds"]); print(*x["recipe"],sep="\n")' "$plan")
test "${#values[@]}" -gt 2
if [[ -e "$out/recipe.sha256" ]]; then
    [[ $(<"$out/recipe.sha256") == "${values[0]}" ]]
else
    for name in latest.pt previous.pt selected.pt training.json profile.json cuda-resume.ok checkpoint-integrity.json completion.json; do
        test ! -e "$out/$name" || { echo "Unbound prior run artifact: $name" >&2; exit 2; }
    done
    printf '%s\n' "${values[0]}" > "$out/recipe.partial"
    mv -- "$out/recipe.partial" "$out/recipe.sha256"
fi
check_export() {
    "$python" -B ../v167-trainfix/completion.py "$out" "$data" "$@" <<< "$plan"
}
verify_completion() {
    check_export > "$out/completion.pending" && mv -- "$out/completion.pending" "$out/completion.json"
}
if [[ -e "$out/training.json" ]]; then
    if verify_completion; then
        exit 0
    fi
    # A partial export can be rebuilt by --resume from a matching final state.
    check_export --recoverable-export
fi
gpu=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits)
[[ "$gpu" != *$'\n'* && "$gpu" =~ A100[^,]*,[[:blank:]]*([0-9]+)$ ]]
(( BASH_REMATCH[1] >= 76000 ))
[[ -z $(nvidia-smi --query-compute-apps=pid --format=csv,noheader) ]]
remaining=$(( values[1] - SECONDS ))
(( remaining > 120 ))
if [[ ! -s "$out/profile.json" ]]; then
    test ! -e "$out/latest.pt" && test ! -e "$out/previous.pt"
    (( remaining > 960 ))
    "$python" -B -u "$engine/profile_gpu.py" --base "$base" --data "$data" --init "$adapter" --out "$out/profile.json" \
        --pin "${values[0]}" --budget 780 >> "$out/training.log" 2>&1
fi
micro=$("$python" -c 'import json,sys; from pathlib import Path; r=json.loads(Path(sys.argv[1]).read_bytes()); assert r["config_sha256"]==sys.argv[2] and r["selected_microbatch"] in (8,12,24); print(r["selected_microbatch"])' "$out/profile.json" "${values[0]}")

train() {
    local time_left=$(( values[1] - SECONDS ))
    (( time_left > 120 )) || return 124
    timeout --signal=TERM --kill-after=240 "$time_left" "$python" -B -u "$engine/train_entry.py" train \
        --base "$base" --data "$data" --out "$out" --init "$adapter" \
        --microbatch "$micro" "${values[@]:2}" "$@" >> "$out/training.log" 2>&1
}

checkpoint_step() {
    "$python" -B -c 'import sys; from pathlib import Path; sys.path.insert(0,sys.argv[2]); from checkpoint_integrity import restore; s=restore(Path(sys.argv[1])); assert s["config"]["device"]=="cuda" and s["optimizer"]["state"] and s["cuda_rng"] is not None; print(s["step"])' "$out" "$engine"
}

if [[ ! -s "$out/cuda-resume.ok" ]]; then
    if [[ ! -e "$out/latest.pt" && ! -e "$out/previous.pt" ]]; then
        train --stop-step 2
    fi
    step=$(checkpoint_step)
    if (( step < 2 )); then
        train --resume --stop-step 2
        step=$(checkpoint_step)
    fi
    if (( step == 2 )); then
        train --resume --stop-step 3
        step=$(checkpoint_step)
    fi
    [[ "$step" == 3 ]]
    printf '%s\n' "${values[0]}" > "$out/cuda-resume.partial"
    mv -- "$out/cuda-resume.partial" "$out/cuda-resume.ok"
fi
[[ $(<"$out/cuda-resume.ok") == "${values[0]}" ]]
train --resume
verify_completion
