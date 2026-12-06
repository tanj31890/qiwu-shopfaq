"""Compare preserved rankers and the scoped candidate on one public scenario panel."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random

from authority import choose
from collect_cpu import expand
from field_policy import choose_field_from_turns


def read(path):
    return json.loads(path.read_bytes())


def predict(cases, arms, thresholds, verified_decisions=None):
    keys = {row["id"] for row in cases}
    if not keys or len(keys) != len(cases) or any(set(arm["rows"]) != keys for arm in arms.values()):
        raise ValueError("Models must be evaluated against exactly the same public cases")
    results = {}
    for case in cases:
        key, fields = case["id"], case["fields"]
        rows = {name: arm["rows"][key] for name, arm in arms.items()}
        output = {name: model[key] for name, model in (verified_decisions or {}).items()}
        orders = {name: row["order"] for name, row in output.items()}
        for name, row in rows.items():
            order = [field for field, _ in row["order"]]
            if len(order) != len(fields) or set(order) != set(fields):
                raise ValueError(f"Field order differs from the public menu: {key}/{name}")
            orders[name] = order
            proof = {}
            if name in thresholds:
                threshold = thresholds[name]
                if not math.isfinite(threshold) or set(row["proofs"]) != set(fields):
                    raise ValueError(f"Missing threshold or proof score: {key}/{name}")
                for field, proof_row in row["proofs"].items():
                    scores = proof_row["cards"]
                    null = proof_row["null"]
                    if set(scores) != set(case["menu"]) or not all(map(math.isfinite, [null, *scores.values()])):
                        raise ValueError(f"Invalid proof score: {key}/{name}/{field}")
                    best = min(scores, key=lambda card: (-scores[card], card))
                    proof[field] = best if scores[best] - null >= threshold else None
            output[name] = dict(order=order, evidence=proof)

        chosen = {field: choose(case["turns"], case["menu"], field).get("card_id") for field in fields}
        output["authority_only"] = dict(order=[], evidence=chosen)
        for name, order in orders.items():
            staged, reason = choose_field_from_turns(case["turns"], fields, order)
            output[name + "_scoped"] = dict(order=staged, evidence=chosen, reason=reason)
        if set(orders) == {"bge", "v151", "v169"}:
            # Keep consensus as an ablation. Agreement can still be wrong.
            best = [order[0] for order in orders.values()]
            preferred, votes = Counter(best).most_common(1)[0]
            order = orders["v169"]
            merged = (preferred, *(field for field in order if field != preferred)) if votes >= 2 else order
            output["consensus_diagnostic"] = dict(order=merged, evidence={})
        results[key] = output
    return results


def grade(cases, selections, labels):
    if set(labels) != set(selections):
        raise ValueError("Labels and predictions use different cases")
    groups = {}
    family_roles = {}
    seen_roles = {}
    for case in cases:
        key, fields = case["id"], case["fields"]
        label = labels[key]
        target, evidence = label["target_field"], label["evidence_by_field"]
        if target is not None and target not in fields:
            raise ValueError(f"Unknown target field: {key}")
        if set(evidence) != set(fields) or any(set(ids) - case["menu"].keys() for ids in evidence.values()):
            raise ValueError(f"Unexpected proof label: {key}")
        for name, row in selections[key].items():
            counts = groups.setdefault(name, Counter())
            order = row["order"]
            if order:
                identity = (name, case["family"], tuple(case["turns"]), tuple(sorted(fields)))
                role = (target, tuple(order))
                if identity in seen_roles and role != seen_roles[identity]:
                    raise ValueError(f"Same dialogue produced inconsistent role predictions: {key}/{name}")
                if identity not in seen_roles:
                    seen_roles[identity] = role
                    if target is None:
                        counts.update(ambiguous_fields=1, explicit_override_on_ambiguous=row.get("reason") in
                                      {"explicit_quantity", "confirmed_field_followup"})
                    else:
                        rank = order.index(target) + 1
                        counts.update(field_rows=1, field_top1=rank == 1, field_top2=rank <= 2,
                                      reciprocal_rank_sum=1 / rank)
                        family_roles.setdefault(name, {}).setdefault(case["family"], []).append(int(rank == 1))
            if not row["evidence"]:
                continue
            for field, answer in row["evidence"].items():
                valid = evidence[field]
                counts.update(clicks=1, supported=bool(valid), correct=answer in valid,
                              wrong=answer is not None and answer not in valid,
                              missing_rejected=not valid and answer is None)
    for metrics in groups.values():
        if metrics["field_rows"]:
            metrics["field_mrr"] = metrics.pop("reciprocal_rank_sum") / metrics["field_rows"]
    return groups, family_roles


def compare(groups, families):
    required = {"bge", "v151", "v169", "v169_scoped"}
    if not required <= groups.keys() or any(not groups[name]["clicks"] for name in required):
        return {"completed": False, "historical_best_verified": False}
    candidate = groups["v169_scoped"]
    refs = {}
    for name in ("bge", "v151", "v169"):
        reference = groups[name]
        if any(candidate[measure] != reference[measure] for measure in ("field_rows", "clicks", "supported")):
            raise ValueError("Comparison populations differ")
        gains = {measure: candidate[measure] - reference[measure]
                 for measure in ("field_top1", "field_top2", "field_mrr", "correct", "missing_rejected")}
        gains["wrong_reduction"] = reference["wrong"] - candidate["wrong"]
        if families[name].keys() != families["v169_scoped"].keys():
            raise ValueError("Compared role families differ")
        paired = []
        for family, old in families[name].items():
            new = families["v169_scoped"][family]
            paired.append(sum((b - a) for a, b in zip(old, new, strict=True)) / len(old))
        rng = random.Random(169)
        samples = sorted(sum(rng.choices(paired, k=len(paired))) / len(paired) for _ in range(4000))
        refs[name] = dict(gains=gains, role_top1_family_mean_gain=sum(paired) / len(paired),
                          role_top1_lower_95_one_sided=samples[199])
    passed = (candidate["wrong"] == 0 and candidate["explicit_override_on_ambiguous"] == 0
              and all(min(arm["gains"].values()) >= -1e-12 for arm in refs.values()))
    return dict(completed=True, point_metrics_meet_all_three_controls=passed, comparisons=refs,
                historical_best_verified=False)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, payload):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for action, fields in (("predict", ("public", "logits", "out")), ("grade", ("public", "predictions", "labels", "out"))):
        command = sub.add_parser(action)
        for field in fields:
            command.add_argument("--" + field, type=Path, required=field != "logits")
        if action == "predict":
            command.add_argument("--historical-predictions", type=Path)
            command.add_argument("--cpu-decisions", type=Path)
    args = parser.parse_args()
    public = read(args.public)
    public_pin = digest(args.public)
    if args.command == "predict":
        if args.cpu_decisions and (args.logits or args.historical_predictions):
            raise ValueError("Use either compact CPU decisions or logits with calibration thresholds")
        logits = read(args.logits) if args.logits else {"public_sha256": public_pin, "arms": {}}
        if logits["public_sha256"] != public_pin:
            raise ValueError("Model logits correspond to another public panel")
        thresholds = {}
        if args.historical_predictions:
            historic = read(args.historical_predictions)["arms"]
            for name, old in zip(("bge", "v151", "v169"), ("frozen", "incumbent", "candidate"), strict=True):
                if name in logits["arms"]:
                    if logits["arms"][name]["checkpoint_sha256"] != historic[old]["checkpoint_sha256"]:
                        raise ValueError(f"Model receipt differs from the historical arm: {name}")
                    thresholds[name] = historic[old]["threshold"]
        evidence = {}
        if args.cpu_decisions:
            compact = read(args.cpu_decisions)
            if compact["public_sha256"] != public_pin or set(compact["arms"]) != {"bge", "v151", "v169"}:
                raise ValueError("Compact result uses another panel or model set")
            evidence = expand(public, compact)
            thresholds = {name: arm["threshold"] for name, arm in compact["arms"].items()}
        write(args.out, dict(public_sha256=public_pin, thresholds=thresholds,
                             rows=predict(public, logits["arms"], thresholds, evidence)))
    else:
        predictions = read(args.predictions)
        if predictions["public_sha256"] != public_pin:
            raise ValueError("Predictions correspond to another public panel")
        scores, families = grade(public, predictions["rows"], read(args.labels))
        write(args.out, dict(public_sha256=public_pin, labels_sha256=digest(args.labels),
                             predictions_sha256=digest(args.predictions), scores=scores,
                             comparisons=compare(scores, families)))
