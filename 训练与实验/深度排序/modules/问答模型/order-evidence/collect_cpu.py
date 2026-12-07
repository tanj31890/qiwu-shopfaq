"""Encode CPU comparison decisions without moving model weights or scores."""

from hashlib import sha256
import json
from pathlib import Path
import sys


def export(folder):
    public = (folder / "public.json").read_bytes()
    logits_bytes = (folder / "logits.json").read_bytes()
    results = json.loads(logits_bytes)
    history = json.loads((folder / "thresholds.json").read_bytes())["arms"]
    pin = sha256(public).hexdigest()
    if results["public_sha256"] != pin:
        raise ValueError("Different evaluation panel")
    cases = json.loads(public)
    arms = {}
    for name, old in (("bge", "frozen"), ("v151", "incumbent"), ("v169", "candidate")):
        arm = results["arms"][name]
        threshold = history[old]["threshold"]
        if arm["checkpoint_sha256"] != history[old]["checkpoint_sha256"]:
            raise ValueError(f"Unexpected checkpoint: {name}")
        encoded = []
        for case in cases:
            row = arm["rows"][case["id"]]
            fields, cards = sorted(case["fields"]), sorted(case["menu"])
            order = "".join(str(fields.index(field)) for field, _ in row["order"])
            picks = []
            for field in fields:
                proof = row["proofs"][field]
                logits = proof["cards"]
                first = min(cards, key=lambda ref: (-logits[ref], ref))
                picks.append(str(cards.index(first)) if logits[first] - proof["null"] >= threshold else "-")
            encoded.append(order + "".join(picks))
        arms[name] = dict(checkpoint_sha256=arm["checkpoint_sha256"], threshold=threshold, decisions="".join(encoded))
    return dict(public_sha256=pin, logits_sha256=sha256(logits_bytes).hexdigest(), arms=arms)


def expand(cases, observations):
    """Restore model decisions in the public panel's ordering."""
    result = {}
    for name, arm in observations["arms"].items():
        compact = arm["decisions"]
        offset = 0
        rows = {}
        for case in cases:
            fields, cards = sorted(case["fields"]), sorted(case["menu"])
            end = offset + len(fields)
            role = compact[offset:end]
            proof = compact[end:end + len(fields)]
            if sorted(role) != [str(index) for index in range(len(fields))] or len(proof) != len(fields):
                raise ValueError(f"Missing or invalid decisions: {name}/{case['id']}")
            order = [fields[int(index)] for index in role]
            evidence = {field: None if index == "-" else cards[int(index)]
                        for field, index in zip(fields, proof, strict=True)}
            rows[case["id"]] = dict(order=order, evidence=evidence)
            offset = end + len(fields)
        if offset != len(compact):
            raise ValueError(f"Surplus decisions: {name}")
        result[name] = rows
    return result


if __name__ == "__main__":
    print(json.dumps(export(Path(sys.argv[1])), ensure_ascii=True, separators=(",", ":"), sort_keys=True))
