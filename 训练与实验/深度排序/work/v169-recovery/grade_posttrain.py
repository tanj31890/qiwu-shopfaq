"""Score the original and continued weights under identical routing."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import re

from collect_cpu import expand
from compare_models import grade, predict, read, write


def audit(panel, decisions):
    seal = read(panel / "seal.json")
    for name, value in seal.items():
        if sha256((panel / name).read_bytes()).hexdigest() != value:
            raise ValueError(f"Changed panel file: {name}")
    compact = read(decisions)
    if (compact["public_sha256"] != seal["public.json"]
            or compact["proof_mode"] != "top_without_threshold"
            or set(compact["arms"]) != {"v169", "continuation"}):
        raise ValueError("Unexpected panel or model set")
    for arm in compact["arms"].values():
        if not re.fullmatch(r"[a-f0-9]{64}",arm["checkpoint_sha256"]):
            raise ValueError("Checkpoint pin missing")
    public = read(panel / "public.json")
    observed = expand(public, compact)
    projected = predict(public, {}, {}, observed)
    labels = read(panel / "labels.json")
    metrics, _ = grade(public, projected, labels)
    gains, notes, regressions, improvements = [], [], [], []
    for case in public:
        if not case["id"].endswith("-full"):
            continue
        key = case["id"]
        truth = labels[key]["target_field"]
        if truth:
            baseline = projected[key]["v169_scoped"]["order"][0]
            current = projected[key]["continuation_scoped"]["order"][0]
            change = int(current == truth)-int(baseline == truth)
            gains.append(change)
            item=dict(family=case["family"], question=case["turns"][-1], target=truth,
                      baseline=baseline, continuation=current)
            if change < 0:
                regressions.append(item)
            elif change > 0:
                improvements.append(item)
            elif current != truth:
                notes.append(item)
    rng = random.Random(169)
    sample = sorted(sum(rng.choices(gains,k=len(gains))) / len(gains) for _ in range(4000))
    raw, scoped = {}, {}
    for arm in observed:
        fields = dict(metrics[arm])
        raw[arm] = {k:v for k,v in fields.items() if k.startswith("field_")}
        raw[arm]["supported_evidence_top1"]=fields["correct"]
        raw[arm]["supported_clicks"]=fields["supported"]
        scoped[arm] = dict(metrics[arm+"_scoped"])
    return dict(panel=seal, families=len({c["family"] for c in public}),
                checkpoint_sha256={k:v["checkpoint_sha256"] for k,v in compact["arms"].items()},
                unthresholded_model=raw, scoped_assistant=scoped,
                paired_delta=sum(gains), lower_95_delta=sample[199], field_regressions=regressions,
                field_improvements=improvements, shared_misses=notes,
                public_activation=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("panel","decisions","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    write(args.out,audit(args.panel,args.decisions))
