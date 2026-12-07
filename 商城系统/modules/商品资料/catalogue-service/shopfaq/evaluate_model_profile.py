"""Paired conditional reranking on the enhanced, labeled development groups."""

import argparse
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace


METRICS = ("all_evidence_at_1", "all_evidence_at_3", "ndcg_at_10")
BOOTSTRAP_SEED = 271828
BOOTSTRAP_DRAWS = 4000
MAX_LENGTH = 512


def stable_hash(values):
    data = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def strings(values):
    return isinstance(values, list) and values and all(isinstance(v, str) and v.strip() for v in values)


def load_profile(path):
    groups = []
    seen = set()
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            key, query, family = (row[k] for k in ("id", "query", "family"))
            if not strings([key, query, family]) or key in seen:
                raise ValueError("invalid id, query or family, or duplicate id")
            tags = row["tags"]
            if not strings(tags) or len(tags) != len(set(tags)):
                raise ValueError("invalid tags")
            candidates = []
            for field in ("positive", "negative"):
                ids, passages = row[field + "_ids"], row[field]
                if not strings(ids) or not strings(passages) or len(ids) != len(passages):
                    raise ValueError(f"invalid {field} ids or passages")
                candidates.extend((i, text, field == "positive") for i, text in zip(ids, passages))
            if (len({i for i, _, _ in candidates}) != len(candidates) or
                    len({" ".join(text.split()) for _, text, _ in candidates}) != len(candidates)):
                raise ValueError("duplicate or conflicting evidence")
            # Both model execution and tie resolution use this label-independent permutation.
            candidates.sort(key=lambda c: (stable_hash([key, c[0]]), c[0]))
            difficulty = row.get("difficulty", "multi_evidence" if len(row["positive"]) > 1 else "single_evidence")
            if not strings([difficulty]):
                raise ValueError("invalid difficulty")
            groups.append(dict(id=key, query=query, family=family, tags=sorted(tags),
                               difficulty=difficulty, candidates=candidates))
            seen.add(key)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}:{line_no}: {exc}") from exc
    if not groups:
        raise ValueError("empty development profile")
    return groups


def evaluate_groups(groups, score):
    rows = []
    for group in groups:
        candidates = group["candidates"]
        scores = list(score(group))
        if len(scores) != len(candidates) or any(not math.isfinite(v) for v in scores):
            raise ValueError(f"invalid scorer output for {group['id']}")
        ranking = sorted(range(len(candidates)), key=scores.__getitem__, reverse=True)
        positives = [i for i, (_, _, relevant) in enumerate(candidates) if relevant]
        ranks = [r for r, i in enumerate(ranking, 1) if candidates[i][2]]
        dcg = sum(1 / math.log2(r + 1) for r in ranks if r <= 10)
        ideal = sum(1 / math.log2(r + 1) for r in range(1, min(10, len(positives)) + 1))
        rows.append({
            "id": group["id"], "family": group["family"], "difficulty": group["difficulty"], "tags": group["tags"],
            "positive_ids": sorted(candidates[i][0] for i in positives), "candidate_count": len(candidates),
            "ranking": [{"id": candidates[i][0], "score": scores[i]} for i in ranking],
            "all_evidence_at_1": int(max(ranks) <= 1), "all_evidence_at_3": int(max(ranks) <= 3),
            "ndcg_at_10": dcg / ideal,
        })
    return rows


def means(rows):
    return {k: sum(r[k] for r in rows) / len(rows) for k in METRICS}


def aggregate(rows):
    return {"groups": len(rows), "family_count": len({r["family"] for r in rows}),
            "candidate_pairs": sum(r["candidate_count"] for r in rows),
            "hits_at_1": sum(r["all_evidence_at_1"] for r in rows),
            "hits_at_3": sum(r["all_evidence_at_3"] for r in rows),
            "possible_at_1": sum(len(r["positive_ids"]) <= 1 for r in rows),
            "possible_at_3": sum(len(r["positive_ids"]) <= 3 for r in rows), **means(rows)}


def report_scores(rows):
    result = {"overall": aggregate(rows), "per_group": rows}
    for field in ("family", "difficulty", "tags"):
        buckets = defaultdict(list)
        for row in rows:
            for label in (row[field] if field == "tags" else [row[field]]):
                buckets[label].append(row)
        result["by_" + field] = {label: aggregate(items) for label, items in sorted(buckets.items())}
    return result


def percentile(sorted_values, fraction):
    position = (len(sorted_values) - 1) * fraction
    lower = math.floor(position)
    return sorted_values[lower] + (position - lower) * (sorted_values[math.ceil(position)] - sorted_values[lower])


def paired(base, tuned):
    if len(base) != len(tuned) or not base:
        raise ValueError("missing paired groups")
    blocks = defaultdict(list)
    changes = {k: {"wins": 0, "losses": 0, "ties": 0} for k in METRICS}
    differences = []
    for before, after in zip(base, tuned):
        if any(before[f] != after[f] for f in ("id", "family", "positive_ids", "candidate_count")) or (
                {c["id"] for c in before["ranking"]} != {c["id"] for c in after["ranking"]}):
            raise ValueError("unaligned paired groups or candidate sets")
        delta = {}
        for key in METRICS:
            delta[key] = after[key] - before[key]
            direction = "wins" if delta[key] > 1e-12 else "losses" if delta[key] < -1e-12 else "ties"
            changes[key][direction] += 1
        blocks[before["family"]].append(delta)
        differences.append({"id": before["id"], "family": before["family"], "delta": delta})
    totals = [(len(items), [sum(r[k] for r in items) for k in METRICS]) for _, items in sorted(blocks.items())]
    rng = random.Random(BOOTSTRAP_SEED)
    samples = [[] for _ in METRICS]
    if len(totals) >= 2:
        for _ in range(BOOTSTRAP_DRAWS):
            chosen = rng.choices(totals, k=len(totals))
            n = sum(size for size, _ in chosen)
            for i, values in enumerate(samples):
                values.append(sum(sums[i] for _, sums in chosen) / n)
    for i, k in enumerate(METRICS):
        values = sorted(samples[i])
        changes[k].update(mean_delta=sum(sums[i] for _, sums in totals) / len(base),
                          ci95=[percentile(values, p) for p in (0.025, 0.975)] if values else None)
    return {"groups": len(base), "families": len(blocks), "bootstrap_seed": BOOTSTRAP_SEED,
            "bootstrap_draws": len(samples[0]), "resampling_unit": "family",
            "estimand": "group-weighted mean of paired tuned-minus-base differences",
            "metrics": changes, "per_group": differences}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", type=Path, default=Path(__file__).resolve().parent / "model-data" / "dev.jsonl")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--tuned", type=Path, help="Selected export generation containing model weights and tokenizer")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() == args.groups.resolve() or any(
        args.output.resolve().is_relative_to(p.resolve()) for p in (args.base, args.tuned) if p):
        parser.error("choose a report path separate from input groups and model directories")
    groups = load_profile(args.groups)
    import torch
    import transformers
    from train import Scorer, base_identity
    from train_support import file_sha, write_json

    settings = SimpleNamespace(tiny=False, device=args.device, model_dir=args.base, max_length=MAX_LENGTH)
    identity = base_identity(settings)
    if args.device == "cuda" and (not torch.cuda.is_available() or not torch.cuda.is_bf16_supported()):
        parser.error("CUDA evaluation requires an available BF16-capable GPU")
    if args.device == "cpu":
        torch.set_num_threads(min(4, torch.get_num_threads()))
    report = {
        "evaluation": "conditional_reranking", "scope": "固定标签候选池内的证据排序，不能衡量全库召回或最终回答正确率。",
        "groups_sha256": file_sha(args.groups), "device": args.device, "max_length": MAX_LENGTH,
        "torch": str(torch.__version__), "transformers": transformers.__version__,
        "device_name": torch.cuda.get_device_name() if args.device == "cuda" else "CPU",
        "batching": "one group per forward, paired truncation and dynamic padding",
        "precision": "fp32" if args.device == "cpu" else "fp32 weights with BF16 autocast",
        "tie_break": "stable SHA256([group_id, candidate_id]) permutation",
        "base_identity": identity,
    }
    tokenizer = None
    vocab = None
    for role, path in (("base", args.base), ("tuned", args.tuned)):
        if path is None:
            continue
        settings.model_dir = path
        scorer = Scorer(settings)
        scorer.model.eval()
        if tokenizer is None:
            tokenizer = scorer.tokenizer
            vocab = tokenizer.get_vocab()
        else:
            if scorer.tokenizer.get_vocab() != vocab or scorer.tokenizer.all_special_ids != tokenizer.all_special_ids:
                raise ValueError("tuned tokenizer vocabulary differs from the frozen base")
            scorer.tokenizer = tokenizer
            weights = sorted(path.glob("*.safetensors")) or sorted(path.glob("pytorch_model*.bin"))
            report["tuned_identity"] = {p.name: file_sha(p) for p in [path / "config.json", *weights]}

        def score(group):
            item = (group["id"], group["query"], [(p, rel) for _, p, rel in group["candidates"]])
            scores, _ = scorer.batch([item])
            return scores[0].cpu().tolist()

        with torch.inference_mode():
            report[role] = report_scores(evaluate_groups(groups, score))
        del scorer
    if "tuned" in report:
        report["paired"] = paired(report["base"]["per_group"], report["tuned"]["per_group"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    print(json.dumps({role: report[role]["overall"] for role in ("base", "tuned") if role in report}))


if __name__ == "__main__":
    main()
