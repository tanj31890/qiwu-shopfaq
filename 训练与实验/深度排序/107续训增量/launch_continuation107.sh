#!/usr/bin/env bash
set -euo pipefail
umask 077
root="$HOME/shopfaq107"
stage="$(cd -- "$(dirname -- "$0")" && pwd)"
work="$root/release/v169/work"
python="$root/release/v149/.venv/bin/python"
base="$root/model-snapshots/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
parent="$root/runs/v169"
out="$root/runs/v169-conversation-fit"
data="$out/data"
expected_parent=19e771c1512c4313ba1d66150d8d0ab49977f34a6eeac2295a123d9c78e6f34f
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
"$python" -B - "$stage" "$work/v169-fit/dataset" "$data" "$parent" "$expected_parent" <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

def h(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()

stage, previous, target, parent = map(Path, sys.argv[1:5])
expected = sys.argv[5]
run = json.loads((parent/"training.json").read_bytes())
if run["selected_step"] != 4496 or run["weights_sha256"] != expected or h(parent/"selected.pt") != expected:
    raise SystemExit("Unexpected v169 parent checkpoint")
manifest = json.loads((stage/"data-manifest.json").read_bytes())
if target.exists():
    if all(h(target/name)==pin for name,pin in manifest["output"].items()):
        raise SystemExit(0)
    raise SystemExit("Existing data do not match the launch plan")
for name,pin in manifest["input"].items():
    if h(previous/name)!=pin:
        raise SystemExit(f"Unexpected archived v169 data: {name}")
with TemporaryDirectory(dir=target.parent) as tmp:
    build = Path(tmp)/"dataset"
    build.mkdir()
    for split in ("train", "dev"):
        name=split+".jsonl"
        (build/name).write_bytes((previous/name).read_bytes()+(stage/(split+"-extension.jsonl")).read_bytes())
    old = json.loads((previous/"cards.json").read_bytes())
    extra = json.loads((stage/"cards-extension.json").read_bytes())
    if old.keys() & extra.keys():
        raise SystemExit("Extension would overwrite archived cards")
    payload = json.dumps(old | extra, ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n"
    (build/"cards.json").write_bytes(payload.encode("utf8"))
    shutil.copyfile(previous/"descriptions.json",build/"descriptions.json")
    for name,pin in manifest["output"].items():
        if h(build/name)!=pin:
            raise SystemExit(f"Invalid materialized data: {name}")
    build.rename(target)
PY
plan=$(sha256sum "$stage/launch_continuation107.sh" "$stage/data-manifest.json" "$work/v169-training/train_entry.py" | awk '{print $1}' | sha256sum | awk '{print $1}')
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
printf 'A100 continuation plan %s, 56628 train / 1506 dev, 4720 steps, GPU %s\n' "$plan" "$gpu"
timeout --signal=TERM --kill-after=90 "$remaining" "$python" -B -u "$work/v169-training/train_entry.py" train \
    --base "$base" --data "$data" --out "$out" --init "$parent/selected.pt" --device cuda \
    --rank 32 --length 256 --batch 24 --microbatch 12 --epochs 2 --lr 1e-5 --seed 160 \
    --negatives 8 --eval-every 2360 --eval-batch 4 --checkpoint-every 25 --threads 2 "${resume[@]}"
