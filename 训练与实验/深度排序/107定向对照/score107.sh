#!/usr/bin/env bash
set -euo pipefail
umask 077
root="$HOME/shopfaq107"
stage="$(cd -- "$(dirname -- "$0")" && pwd)"
baseline="$root/runs/v169-conversation-fit/selected.pt"
candidate="$root/runs/v169-targeted-fit"
python="$root/release/v149/.venv/bin/python"
base="$root/model-snapshots/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
export SHOPFAQ_CODE_WORK="$root/release/v169/work"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
cd "$stage"
sha256sum -c INPUTS.sha256
exec 9>posttrain.lock
flock -n 9
[[ -s "$candidate/training.json" && -s "$candidate/selected.pt" ]]
[[ -z $(nvidia-smi --query-compute-apps=pid --format=csv,noheader) ]]
"$python" -B -u score_models.py --base "$base" --skip-frozen --continuation "$baseline" \
    --targeted "$candidate/selected.pt" --public public.json --out logits.json --device cuda --threads 2
"$python" -B - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
public = Path("public.json").read_bytes()
raw = Path("logits.json").read_bytes()
result = json.loads(raw)
assert result["public_sha256"] == sha256(public).hexdigest()
arms = {}
for name, arm in result["arms"].items():
    data = []
    for row in json.loads(public):
        fields, cards = sorted(row["fields"]), sorted(row["menu"])
        model = arm["rows"][row["id"]]
        role = "".join(str(fields.index(item[0])) for item in model["order"])
        proof = ""
        for field in fields:
            scores = model["proofs"][field]["cards"]
            top = min(cards,key=lambda ref:(-scores[ref],ref))
            proof += str(cards.index(top))
        data.append(role+proof)
    arms[name] = {"checkpoint_sha256": arm["checkpoint_sha256"], "decisions": "".join(data)}
with Path("posttrain-decisions.json").open("x", encoding="utf8") as stream:
    json.dump({"public_sha256":result["public_sha256"],"logits_sha256":sha256(raw).hexdigest(),
               "proof_mode":"top_without_threshold", "arms":arms},stream,separators=(",",":"),sort_keys=True)
PY
sha256sum posttrain-decisions.json
