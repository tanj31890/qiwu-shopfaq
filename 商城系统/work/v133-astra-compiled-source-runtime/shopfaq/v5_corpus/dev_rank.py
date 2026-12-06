"""Rank real development candidate sets using an offline local cross-encoder on CPU."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from models import LocalScores


def records(name):
    return [json.loads(line) for line in (ROOT / "dev" / name).read_text(encoding="utf-8").splitlines()]


def summarize(ranks):
    return {"n": len(ranks), "top1": ranks.count(1), "top3": sum(r <= 3 for r in ranks),
            "ndcg_at_10": sum(1 / math.log2(r + 1) if r <= 10 else 0.0 for r in ranks) / len(ranks)}


def evaluate(snapshot, output, threads):
    import torch
    torch.set_num_threads(threads)
    groups = {r["id"]: r for r in records("rank.jsonl")}
    lookup = {d["doc_id"]: d for d in records("docs.jsonl")}
    scorer = LocalScores(str(snapshot), "cpu")
    by_kind = defaultdict(list)
    per_case = []
    for case in records("cases.jsonl"):
        key = case["case_id"]
        if key not in groups:
            continue
        candidate_ids = case["candidate_ids"]
        scores = scorer(groups[key]["query"], [lookup[ref]["text"] for ref in candidate_ids])
        ranked = sorted(zip(scores, candidate_ids), key=lambda pair: (-pair[0], pair[1]))
        gold = groups[key]["positive_ids"][0]
        rank = next(i for i, (_, ref) in enumerate(ranked, 1) if ref == gold)
        by_kind[case["kind"]].append(rank)
        per_case.append(dict(case_id=key, kind=case["kind"], gold_rank=rank, top_ref=ranked[0][1]))
        if len(per_case) % 20 == 0:
            print(f"{len(per_case)} / {len(groups)}", flush=True)
    report = dict(device="cpu", snapshot=snapshot.name, corpus="frozen v5 dev, all answerable cases",
                  manifest_sha256=hashlib.sha256((ROOT / "manifest.json").read_bytes()).hexdigest(),
                  ranks_only=True, total=summarize([r["gold_rank"] for r in per_case]),
                  by_kind={k: summarize(v) for k, v in sorted(by_kind.items())}, rows=per_case)
    output.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(report["total"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--threads", default=4, type=int)
    args = p.parse_args()
    evaluate(args.snapshot, args.output, args.threads)
