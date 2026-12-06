"""Grade the targeted run with frozen labels kept off the training host."""

import argparse
from hashlib import sha256
from pathlib import Path

from build_memory_panel import PRODUCTS
from collect_cpu import expand
from compare_models import grade, predict, read, write

BASELINE = "7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662"
ARMS = ("continuation", "targeted")
METRICS = ("field_top1", "field_top2", "supported_raw_evidence_top1")


def assessment(panel, decisions):
    seal = read(panel/"seal.json")
    for name, pin in seal.items():
        if sha256((panel/name).read_bytes()).hexdigest() != pin:
            raise ValueError(f"Changed panel: {name}")
    record = read(decisions)
    if (record["public_sha256"] != seal["public.json"] or set(record["arms"]) != set(ARMS)
            or record["proof_mode"] != "top_without_threshold"
            or record["arms"]["continuation"]["checkpoint_sha256"] != BASELINE):
        raise ValueError("Training assessment lineage or panel mismatch")
    rows = read(panel/"public.json")
    labels = read(panel/"labels.json")
    raw = expand(rows, record)
    output = predict(rows, {}, {}, raw)
    sections, transitions = {}, {}
    for population, fresh in (("regression",False),("new_families",True)):
        for use, followup in (("direct",False),("followup",True)):
            section = f"{population}_{use}"
            items = [row for row in rows if (int(row["family"][3:]) > 970+len(PRODUCTS)) == fresh
                     and row["id"].endswith("-memory") == followup]
            keys = [row["id"] for row in items]
            values,_ = grade(items, {k:output[k] for k in keys}, {k:labels[k] for k in keys})
            scores = {arm: dict(field_top1=values[arm]["field_top1"], field_top2=values[arm]["field_top2"],
                                fields=values[arm]["field_rows"], supported_raw_evidence_top1=values[arm]["correct"],
                                scoped=dict(values[arm+"_scoped"])) for arm in ARMS}
            sections[section] = scores
            transitions[section] = []
            for k in keys:
                if "-full" not in k:
                    continue
                field = labels[k]["target_field"]
                positions = {arm: raw[arm][k]["order"].index(field)+1 for arm in ARMS}
                if positions["continuation"] != positions["targeted"] or positions["targeted"] > 1:
                    transitions[section].append(dict(case=k, target=field, ranks=positions))
    no_regression = all(result["targeted"][metric] >= result["continuation"][metric]
                        for result in sections.values() for metric in METRICS)
    fresh = sections["new_families_followup"]
    improved = fresh["targeted"]["field_top1"] > fresh["continuation"]["field_top1"]
    intact = all(result["targeted"]["scoped"]["wrong"]==0
                 and result["targeted"]["scoped"]["missing_rejected"]==result["continuation"]["scoped"]["missing_rejected"]
                 for result in sections.values())
    return dict(seal=seal, optimizer_steps=280, train_groups=2226, validation_groups=432,
                arms={k:v["checkpoint_sha256"] for k,v in record["arms"].items()},
                logits_sha256=record["logits_sha256"], sections=sections, diagnostic_ranks=transitions,
                ranking_and_evidence_not_regressed=no_regression, new_family_followup_top1_improved=improved,
                scoped_evidence_intact=intact, selected_weight="targeted" if no_regression and improved and intact else "continuation")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("panel","decisions","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    write(args.out,assessment(args.panel,args.decisions))
