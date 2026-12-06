"""Trace reranker use in actual Shop replies and the separate legacy retrieval diagnostic on the frozen dev set."""

import argparse
import hashlib
import json
from pathlib import Path

from engine import ROOT, Shop
from evaluate import exact, query_for, records, source_key, supported
from models import LocalScores


DEV = ROOT / "data" / "cases" / "dev.jsonl"


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


class TracedShop(Shop):
    def __init__(self, ranker, embedding):
        self.retrievals = []
        self.score_calls = 0

        def scored(query, passages):
            self.score_calls += 1
            return ranker(query, passages)

        super().__init__(rerank=scored if ranker is not None else None, dense=embedding)

    def candidates(self, query, as_of, product_ids=(), limit=12, use_reranker=True):
        calls_before = self.score_calls
        result = super().candidates(query, as_of, product_ids, limit, use_reranker)
        self.retrievals.append({"query": query, "as_of": as_of, "product_ids": list(product_ids),
                                "limit": limit, "ranker_calls": self.score_calls - calls_before,
                                "ranking": [source_key(row) for row in result]})
        return result


def gold_checks(reply, expected):
    citations = {source_key(row) for row in reply["citations"]}
    return {"action": reply["action"] == expected["action"],
            "missing": set(reply["missing"]) == set(expected["missing"]),
            "facts": all(key in reply["facts"] and exact(reply["facts"][key], value)
                         for key, value in expected["facts"].items()),
            "evidence": (supported(expected["evidence_sets"], citations) if expected["evidence_sets"]
                         else expected["action"] != "uncovered" or not citations)}


def run_arm(cases, ranker, embedding):
    shop = TracedShop(ranker, embedding)
    document_ids = {source_key(row) for row in shop.documents}
    results = []
    for case in cases:
        shop.retrievals = []
        expected, context = case["expected"], case.get("context", {})
        reply = shop.resolve(case["messages"], context.copy())
        business_calls = list(shop.retrievals)
        # Mode labels describe installed adapters. Only traced calls establish use.
        response = {key: digest(value) for key, value in reply.items() if key != "mode"}
        required = [refs for refs in expected["evidence_sets"] if refs and set(refs) <= document_ids]
        proxy = None
        if expected["action"] == "answer" and required:
            query, products = query_for(shop, case)
            ranked = shop.candidates(query, context.get("as_of", shop.as_of), products, limit=12)
            ids = [source_key(row) for row in ranked]
            proxy = {"query": query, "product_ids": products, "ranked_pool": ids,
                     "pool_complete": supported(required, set(ids)),
                     "complete_at_5": supported(required, set(ids[:5]))}
        results.append({"id": case["id"], "business_retrievals": business_calls,
                        "business_ranker_calls": sum(row["ranker_calls"] for row in business_calls),
                        "business_action": reply["action"], "business_text": reply["text"],
                        "business_citations": [source_key(row) for row in reply["citations"]],
                        "business_response_field_hashes": response,
                        "business_gold_checks": gold_checks(reply, expected), "proxy": proxy})
    probes = [row["proxy"] for row in results if row["proxy"] is not None]
    return {"summary": {"cases": len(results), "business_retrieval_cases":
                        sum(bool(row["business_retrievals"]) for row in results),
                        "business_ranker_called_cases": sum(row["business_ranker_calls"] > 0 for row in results),
                        "business_four_checks_passed": sum(all(row["business_gold_checks"].values()) for row in results),
                        "proxy_eligible": len(probes), "proxy_complete_at_5": sum(p["complete_at_5"] for p in probes)},
            "rows": results}


def compare(before, after):
    changes = []
    wins = losses = proxy_wins = proxy_losses = 0
    if [r["id"] for r in before["rows"]] != [r["id"] for r in after["rows"]]:
        raise ValueError("Development cases are not aligned.")
    for left, right in zip(before["rows"], after["rows"]):
        a, b = left["business_response_field_hashes"], right["business_response_field_hashes"]
        changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if changed:
            changes.append({"id": left["id"], "changed_response_fields": changed})
        first, last = all(left["business_gold_checks"].values()), all(right["business_gold_checks"].values())
        wins += last and not first
        losses += first and not last
        lp, rp = left["proxy"], right["proxy"]
        if (lp is None) != (rp is None):
            raise ValueError("Proxy eligibility changed between arms.")
        if lp is not None:
            if lp["query"] != rp["query"] or set(lp["ranked_pool"]) != set(rp["ranked_pool"]):
                raise ValueError("Unaligned proxy candidate pool.")
            proxy_wins += rp["complete_at_5"] and not lp["complete_at_5"]
            proxy_losses += lp["complete_at_5"] and not rp["complete_at_5"]
    return {"changed_business_replies": len(changes), "changes": changes,
            "business_gold_wins": wins, "business_gold_losses": losses,
            "proxy_at_5_wins": proxy_wins, "proxy_at_5_losses": proxy_losses}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, help="Optional original BGE reranker snapshot")
    parser.add_argument("--tuned", type=Path, help="Optional fine-tuned export, compared with --base")
    parser.add_argument("--embedding", type=Path, help="Optional shared frozen BGE-M3 retriever for every arm")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--output", type=Path, help="Write per-case JSON to a fresh file")
    args = parser.parse_args()
    if args.tuned and not args.base:
        parser.error("--tuned requires --base")
    if args.output and args.output.exists():
        parser.error("--output must be a new path")
    cases = records(DEV)
    if not cases or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Expected nonempty development cases and unique IDs.")
    embedding = LocalScores(args.embedding, args.device, embedding=True) if args.embedding else None
    arms = {"retrieval_only": run_arm(cases, None, embedding),
            "reverse_retrieval_order": run_arm(cases, lambda _, docs: list(range(len(docs))), embedding)}
    for role, path in (("base", args.base), ("tuned", args.tuned)):
        if path:
            scorer = LocalScores(path, args.device)
            arms[role] = run_arm(cases, scorer, embedding)
            del scorer
    pairs = {"retrieval_only_vs_reverse": compare(arms["retrieval_only"], arms["reverse_retrieval_order"])}
    if args.base:
        pairs["retrieval_only_vs_base"] = compare(arms["retrieval_only"], arms["base"])
    if args.tuned:
        pairs["base_vs_tuned"] = compare(arms["base"], arms["tuned"])
    report = {"scope": "Real Shop.resolve FAQ replies on legacy dev; Qwen routing is off in every arm. "
                       "The proxy separately recomputes query_for, top 12 and top 5. "
                       "The enhanced 88-case fixed candidate profile is a separate evaluation.",
              "dev_sha256": hashlib.sha256(DEV.read_bytes()).hexdigest(),
              "facts_sha256": hashlib.sha256((ROOT/"data"/"facts.json").read_bytes()).hexdigest(),
              "device": args.device, "embedding": str(args.embedding) if args.embedding else None,
              "base": str(args.base) if args.base else None, "tuned": str(args.tuned) if args.tuned else None,
              "arms": arms, "paired": pairs}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(report, output, ensure_ascii=False, indent=2)
            output.write("\n")
    print(json.dumps({"arms": {name: arm["summary"] for name, arm in arms.items()}, "paired": pairs},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
