"""Isolate retrieval, reranking and reply checks on the existing unsealed development set."""

import argparse
from collections import Counter
from copy import copy
from pathlib import Path

from engine import ROOT, Shop
from evaluate import exact, query_for, records, source_key, supported, write_report
from models import LocalScores


DEV = ROOT / "data" / "cases" / "dev.jsonl"


def reply_pass(reply, expected):
    seen = {source_key(ref) for ref in reply["citations"]}
    return (reply["action"] == expected["action"] and set(reply["missing"]) == set(expected["missing"])
            and all(name in reply["facts"] and exact(reply["facts"][name], value)
                    for name, value in expected["facts"].items())
            and supported(expected["evidence_sets"], seen))


def diagnose(shop):
    docs = {source_key(row): row for row in shop.documents}
    rows = []
    for case in records(DEV):
        expected = case["expected"]
        sufficient = [group for group in expected["evidence_sets"] if group and all(key in docs for key in group)]
        if expected["action"] != "answer" or not sufficient:
            continue
        context = case.get("context", {})
        as_of = context.get("as_of", shop.as_of)
        query, products = query_for(shop, case)
        retrieved = shop.candidates(query, as_of, products, limit=12, use_reranker=False)
        ranked = shop.candidates(query, as_of, products, limit=12)
        pool_keys = [source_key(row) for row in retrieved]
        top_keys = [source_key(row) for row in ranked[:5]]
        if set(pool_keys) != {source_key(row) for row in ranked}:
            raise ValueError("The reranker changed the candidate pool")
        found = supported(sufficient, set(pool_keys))
        complete = supported(sufficient, set(top_keys))
        regular = reply_pass(shop.resolve(case["messages"], context), expected)

        with_evidence = copy(shop)
        evidence = [docs[key] for key in sufficient[0]]
        with_evidence.candidates = lambda *_args, limit=12, **_kwargs: evidence[:limit]
        oracle = reply_pass(with_evidence.resolve(case["messages"], context), expected)
        if not found:
            stage = "retrieval_gap"
        elif not complete:
            stage = "ranking_gap"
        elif not regular:
            stage = "reply_check"
        else:
            stage = "passes"
        rows.append({"id": case["id"], "candidate_ids": pool_keys, "top5_ids": top_keys,
                     "pool_complete": found, "top5_complete": complete,
                     "normal_business_reply": regular, "full_evidence_business_reply": oracle, "diagnosis": stage})
    return {"scope": "Existing development FAQ rows with applicable retrievable evidence sets",
            "oracle_scope": "Business engine with the first complete reviewed evidence set injected",
            "counts": dict(Counter(row["diagnosis"] for row in rows)), "eligible_rows": len(rows), "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embedding")
    parser.add_argument("--reranker")
    parser.add_argument("--device", default="cpu", choices=("cpu", "cuda"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    dense = LocalScores(args.embedding, args.device, embedding=True) if args.embedding else None
    ranker = LocalScores(args.reranker, args.device) if args.reranker else None
    report = diagnose(Shop(rerank=ranker, dense=dense))
    report["mode"] = {"embedding": str(args.embedding or "off"), "reranker": str(args.reranker or "BM25"),
                      "device": args.device}
    write_report(args.output, report)
    print(f"{report['eligible_rows']} unsealed cases | {report['counts']}")


if __name__ == "__main__":
    main()
