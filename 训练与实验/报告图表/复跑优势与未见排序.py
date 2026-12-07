"""Recompute the evidenced field ranks on both fixed panels with the deployed LoRA."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent


def read(path):
    raw = path.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "优势与未见排序补测.json")
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
                      TOKENIZERS_PARALLELISM="false")
    spec = spec_from_file_location("previous_rank", HERE / "独立排序对照.py")
    rank = module_from_spec(spec)
    spec.loader.exec_module(rank)
    sys.path[:0] = [str(rank.WORK / "v169-recovery"), str(rank.APP / "work/v169-model")]
    import field_suggestions as fs
    from score_models import AXES, engine, masked, render, requested, score_unique_pairs, use_null

    panels = {}
    prepared = {}
    for key, input_count in (("advantage", 72), ("unseen", 40)):
        folder = rank.WORK / f"v169-{key}-panel"
        public, public_pin = read(folder / "public.json")
        labels, label_pin = read(folder / "labels.json")
        if len(public) != input_count or {row["id"] for row in public} != labels.keys():
            raise ValueError(f"Invalid panel size or unmatched labels: {key}")
        records, excluded, picked = [], [], []
        for example in public:
            case_id = example["id"]
            gold = labels[case_id]["target_field"]
            evidence = labels[case_id]["evidence_by_field"].get(gold, [])
            if gold not in example["roles"] or not evidence:
                excluded.append(dict(id=case_id, gold=gold, reason="target has no labeled evidence in this menu"))
                continue
            if not set(evidence) <= example["menu"].keys():
                raise ValueError(f"Evidence points outside menu: {case_id}")
            records.append(dict(id=case_id, family=example["family"], gold=gold, evidence=evidence,
                                turns=example["turns"], scores={}, orders={}, ranks={}))
            picked.append(example)
        catalogue = {row["family"]: row["roles"] for row in picked}
        if any(catalogue[row["family"]] != row["roles"] for row in picked):
            raise ValueError(f"Inconsistent role definitions: {key}")
        cards, requests, groups = requested(picked, catalogue, render, masked, AXES)
        requests = [row for row in requests if row[-1] == "v160_scope_role"]
        prepared[key] = (cards, requests, groups)
        engine.use_null = use_null
        options = SimpleNamespace(device="cpu", length=256)
        left, right, _, sizes = engine.pairs(requests, cards, options, None, engine.NULL)
        offset = 0
        for row, size, (case_id, fields, _) in zip(records, sizes, groups, strict=True):
            if row["id"] != case_id or size != len(fields) or row["gold"] not in fields:
                raise ValueError(f"Unexpected field list: {case_id}")
            row["query"] = left[offset]
            row["candidates"] = dict(zip(fields, right[offset:offset + size], strict=True))
            offset += size
        panels[key] = dict(input_count=input_count, public_sha256=public_pin, labels_sha256=label_pin,
                           rows=records, excluded=excluded)
        print(key, len(records), "included;", len(excluded), "excluded", flush=True)

    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    base = rank.APP / "models/bge-reranker-v2-m3"
    pins = fs.verify_base(base)
    adapter = rank.APP / "work/v169-targeted-panel/selected.pt"
    receipt, _ = read(rank.PANEL / "result.json")
    adapter_sha = fs.digest(adapter)
    if adapter_sha != receipt["arms"][receipt["selected_weight"]]:
        raise ValueError("Unexpected release-selected LoRA")
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    for arm in ("frozen_reranker", "released"):
        model = AutoModelForSequenceClassification.from_pretrained(
            base, local_files_only=True, num_labels=1, use_safetensors=True)
        if arm == "released":
            model = fs.attach_adapter(model, pins, adapter)
        for key, (cards, requests, groups) in prepared.items():
            print("Scoring", key, arm, flush=True)
            outputs = score_unique_pairs(model, requests, cards, tokenizer, options)
            for row, (values, _, _) in zip(panels[key]["rows"], outputs, strict=True):
                scores = dict(zip(row["candidates"], values, strict=True))
                order = rank.candidate_order(scores)
                row["scores"][arm] = scores
                row["orders"][arm] = order
                row["ranks"][arm] = order.index(row["gold"]) + 1
        del model
    for key, panel in panels.items():
        rows = panel["rows"]
        stats = {}
        for arm in ("frozen_reranker", "released"):
            ranks = [row["ranks"][arm] for row in rows]
            stats[arm] = dict(n=len(ranks), top1=ranks.count(1), top2=sum(r <= 2 for r in ranks),
                              mrr=sum(1 / r for r in ranks) / len(ranks), ranks=dict(Counter(ranks)))
        shifts = Counter()
        for row in rows:
            before, after = (row["ranks"][arm] for arm in ("frozen_reranker", "released"))
            shifts["better" if after < before else "worse" if after > before else "equal"] += 1
        panel["summary"] = dict(arms=stats, released_vs_frozen=dict(shifts))
        print(key, panel["summary"], flush=True)
    payload = dict(device="cpu", threads=args.threads, base_sha256=pins, adapter_sha256=adapter_sha,
                   protocol="Same field-only role candidates per query, exiting before evidence selection. "
                   "Include each fixed item whose target field is a candidate and whose sealed label specifies "
                   "at least one evidence card in its menu. Rank ties by field name. Use the deployed LoRA "
                   "checkpoint for both panels, paired with the identical frozen base. "
                   "No historical decisions from earlier checkpoints pooled into these results.", panels=panels)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
