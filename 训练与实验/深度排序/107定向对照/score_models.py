"""Record logits from the pinned model arms using public evaluation inputs only."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace


WORK = Path(os.environ.get("SHOPFAQ_CODE_WORK", Path(__file__).resolve().parents[1])).resolve()
sys.path[:0] = [str(WORK / folder) for folder in ("v160-training", "v161-training", "v169-training")]
from build import AXES, masked
from history import render
from postflight import requested
from train_entry import engine, use_null


def read(path):
    return json.loads(path.read_bytes())


def write(path, payload):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        stream.write("\n")


def score_unique_pairs(model, rows, cards, tokenizer, options):
    """Score each distinct query and document once across matched menus."""
    import torch

    left, right, targets, sizes = engine.pairs(rows, cards, options, None, engine.NULL)
    pairs = list(zip(left, right, strict=True))
    unique = sorted(set(pairs), key=lambda pair: (len(pair[0]) + len(pair[1]), pair))
    values = {}
    model.eval()
    with torch.inference_mode():
        for i in range(0, len(unique), 16):
            batch = unique[i:i + 16]
            queries, snippets = zip(*batch, strict=True)
            packet = tokenizer(list(queries), list(snippets), padding=True, truncation="longest_first",
                               max_length=options.length, pad_to_multiple_of=8, return_tensors="pt").to(options.device)
            logits = engine.logits(model, packet, options).tolist()
            if not all(map(math.isfinite, logits)):
                raise ValueError("Non-finite logits")
            values.update(zip(batch, logits, strict=True))
    offset = 0
    for size, target, row in zip(sizes, targets, rows, strict=True):
        yield [values[pair] for pair in pairs[offset:offset + size]], target, row[-1]
        offset += size


def score(args):
    import torch
    from peft import set_peft_model_state_dict
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_num_threads(args.threads)
    engine.use_null = use_null
    base = engine.metadata(args.base)
    if base != read(WORK / "v151-maturity/bge.json")["files"]:
        raise ValueError("Model base does not match the release pin")
    cases = read(args.public)
    catalogue = {row["family"]: row["roles"] for row in cases}
    if any(catalogue[row["family"]] != row["roles"] for row in cases):
        raise ValueError("Inconsistent role definitions within a product family")
    cards, rows, groups = requested(cases, catalogue, render, masked, AXES)
    if args.roles_only:
        rows = [row for row in rows if row[-1] == "v160_scope_role"]
    tokenizer = AutoTokenizer.from_pretrained(args.base, local_files_only=True)
    options = SimpleNamespace(device=args.device, length=256, eval_batch=4)
    arms = {}
    for name, checkpoint in zip(("bge", "v151", "v169", "continuation", "memory", "targeted"),
                                (None, args.v151, args.v169, args.continuation, args.memory, args.targeted), strict=True):
        if name == "bge" and args.skip_frozen:
            continue
        if name != "bge" and checkpoint is None:
            continue
        pin = None
        if checkpoint:
            cfg = read(checkpoint.with_name("training.json"))
            with checkpoint.open("rb") as stream:
                pin = sha256()
                for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    pin.update(block)
                pin = pin.hexdigest()
            state = torch.load(checkpoint, map_location="cpu", weights_only=True)
            expect = {"v151":4062, "v169":4496, "continuation":cfg["selected_step"], "memory":2366, "targeted":280}[name]
            if (cfg["weights_sha256"] != pin or cfg["selected_step"] != expect or state["step"] != expect
                    or state["config"]["base"] != base or state["config"]["rank"] != 32):
                raise ValueError(f"Unexpected checkpoint receipt: {name}")
            if name == "continuation" and (cfg["optimizer_steps"] != 4720 or cfg["train_groups"] != 56628
                    or expect not in (2360,4720) or state["config"]["initialization"]
                    != "19e771c1512c4313ba1d66150d8d0ab49977f34a6eeac2295a123d9c78e6f34f"):
                raise ValueError("Unexpected continuation lineage or step count")
            if name == "memory" and (cfg["optimizer_steps"] != 2366 or cfg["train_groups"] != 56772
                    or state["config"]["initialization"]
                    != "7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662"):
                raise ValueError("Unexpected memory-checkpoint lineage or step count")
            if name == "targeted" and (cfg["optimizer_steps"] != 280 or cfg["train_groups"] != 2226
                    or state["config"]["initialization"]
                    != "7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662"):
                raise ValueError("Unexpected targeted lineage or step count")
            model = engine.model_for(args.base, 32, args.device)
            if set_peft_model_state_dict(model, state["model"]).unexpected_keys:
                raise ValueError(f"Unexpected adapter tensors: {name}")
        else:
            model = AutoModelForSequenceClassification.from_pretrained(args.base, local_files_only=True, num_labels=1).to(args.device)
        print(f"Scoring {name} on {args.device}", flush=True)
        values = score_unique_pairs(model, rows, cards, tokenizer, options)
        outputs = {}
        for key, fields, originals in groups:
            logits, _, _ = next(values)
            order = sorted(zip(fields, logits, strict=True), key=lambda item: (-item[1], item[0]))
            proof_scores = {}
            if not args.roles_only:
                for field in fields:
                    vals, _, _ = next(values)
                    options_by_id = dict(zip(originals, vals[:-1], strict=True))
                    proof_scores[field] = {"cards": options_by_id, "null": vals[-1]}
            outputs[key] = {"order": order, "proofs": proof_scores}
        if next(values, None) is not None:
            raise ValueError("Inference yielded surplus results")
        if any(not math.isfinite(logit) for row in outputs.values() for _, logit in row["order"]):
            raise ValueError(f"Non-finite role scores: {name}")
        arms[name] = {"checkpoint_sha256": pin, "rows": outputs}
        print(f"Finished {name}", flush=True)
        del model
    return {"base": base, "public_sha256": sha256(args.public.read_bytes()).hexdigest(), "arms": arms}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "public", "out", "v151", "v169", "continuation", "memory", "targeted"):
        parser.add_argument("--" + name, type=Path, required=name in {"base", "public", "out"})
    parser.add_argument("--roles-only", action="store_true")
    parser.add_argument("--skip-frozen",action="store_true")
    parser.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    write(args.out, score(args))
