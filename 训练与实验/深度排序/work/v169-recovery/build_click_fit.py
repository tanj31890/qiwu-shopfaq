"""Derive field-click supervision from the existing simulated v167 fitting pairs."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

from authority import locked_prompt


WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / "v169-training"))
from history import render


def build():
    spec = importlib.util.spec_from_file_location("v167_fitting", WORK / "v167-data/build.py")
    fitting = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fitting)
    previous_rows, cards, _ = fitting.contrasts()
    pairs = defaultdict(list)
    for row in previous_rows:
        pairs[row["scope_intent"]].append(row)

    result = []
    for pair_id, pair in sorted(pairs.items()):
        full = [row for row in pair if row["gold"]]
        if len(pair) != 2 or len(full) != 1 or pair[0]["turns"] != pair[1]["turns"]:
            raise ValueError(f"Invalid source pair: {pair_id}")
        reference = {fitting.parsed(cards[key])["field"]: key for key in full[0]["ids"]}
        if len(reference) != 3:
            raise ValueError(f"Invalid field menu: {pair_id}")
        for row in pair:
            verified_menu = fitting.verification_menu({key: cards[key] for key in row["ids"]})
            prompts = set()
            for field, key in sorted(reference.items()):
                gold = [key] if key in row["ids"] else []
                verdict = fitting.confirm(row["turns"], verified_menu, field)
                checked = [verdict["card_id"]] if verdict["action"] == "cite" else []
                if gold != checked:
                    raise ValueError(f"Field authority disagreement: {pair_id}/{field}: {verdict}")
                prompt = locked_prompt(row["turns"], field, lambda _turns, focus: focus)
                prompts.add(render(row["turns"], prompt))
                result.append(dict(turns=row["turns"], focus=prompt, ids=row["ids"], gold=gold,
                                   scenario="v160_scope_proof", scope_family=row["scope_family"],
                                   scope_intent=f"{pair_id}-explicit-{field}", selected_field=field))
            if len(prompts) != len(reference):
                raise ValueError(f"Click prompts collapse to the same text: {pair_id}")

    dataset = WORK / "v169-fit/dataset"
    manifest = json.loads((dataset / "receipt.json").read_bytes())
    train = dataset / "train.jsonl"
    if fitting.digest(train) != manifest["files"]["train.jsonl"]:
        raise ValueError("v169 fitting hash mismatch")
    families = {row["scope_family"] for row in result}
    card_ids = set(cards)
    train_keys = set()
    with train.open(encoding="utf8") as stream:
        for row in map(json.loads, stream):
            if row.get("scope_family") in families and row.get("scope_intent") in pairs:
                train_keys.add((tuple(row["turns"]), tuple(row["ids"])))
    if train_keys != {(tuple(row["turns"]), tuple(row["ids"])) for row in result}:
        raise ValueError("An extension row was not sourced from the v169 fitting set")
    with (dataset / "dev.jsonl").open(encoding="utf8") as stream:
        for row in map(json.loads, stream):
            if row.get("scope_family") in families or card_ids.intersection(row["ids"]):
                raise ValueError("Fitting rows overlap the v169 development catalogue")
    counts = Counter("supported" if row["gold"] else "missing" for row in result)
    if counts != {"supported": 300, "missing": 60} or len(families) != 20:
        raise ValueError(f"Unexpected extension size: {counts}")
    body = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in result).encode("utf8")
    return body, dict(rows=len(result), counts=dict(counts), families=len(families),
                      fit_source_sha256=manifest["files"]["train.jsonl"], extension_sha256=sha256(body).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    body, receipt = build()
    with args.out.open("xb") as stream:
        stream.write(body)
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
