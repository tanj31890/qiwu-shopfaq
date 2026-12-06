"""Measure deterministic facts and evidence independently of answer wording."""

import argparse
import hashlib
import json
import math
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from engine import ROOT, Shop
from models import LocalRouter, LocalScores


def records(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def source_key(source):
    return f'{source["id"]}@{source["version"]}'


def query_for(shop, case):
    context = case.get("context", {})
    utterance = case["messages"][-1]["content"]
    recent = [msg["content"] for msg in case["messages"][:-1] if msg["role"] == "user"]
    ids = list(dict.fromkeys(
        [key for key in (context.get("product_id"), context.get("compare_product_id")) if key in shop.products]
        + shop._product_mentions(utterance)
    ))
    products = [shop.products[key]["name"] for key in ids]
    return " ".join([*recent[-1:], utterance, *products])[-256:], ids


def supported(expected, found):
    return any(required and set(required) <= found for required in expected)


def exact(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(exact(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(exact(value, gold) for value, gold in zip(actual, expected))
    return actual == expected


def evaluate(shop, cases, label, mode, facts_path):
    measured = []
    actions = Counter()
    latencies = []
    failures = []
    for case in records(cases):
        expected = case["expected"]
        start = time.perf_counter()
        reply = shop.resolve(case["messages"], case.get("context", {}))
        latencies.append((time.perf_counter() - start) * 1000)
        cited = {source_key(source) for source in reply["citations"]}
        errors = []
        if expected["action"] != reply["action"]:
            errors.append("行为")
        if set(expected["missing"]) != set(reply["missing"]):
            errors.append("待补条件")
        if any(key not in reply["facts"] or not exact(reply["facts"][key], value)
               for key, value in expected["facts"].items()):
            errors.append("关键事实")
        if expected["evidence_sets"] and not supported(expected["evidence_sets"], cited):
            errors.append("证据组合")
        if not expected["evidence_sets"] and expected["action"] == "uncovered" and cited:
            errors.append("额外证据")
        if any(citation not in shop.sources for citation in
               [(item["id"], item["version"]) for item in reply["citations"]]):
            errors.append("引用失效")
        active = shop.active_policies(reply["context"].get("as_of", shop.as_of))
        if any((ref["id"] in active and ref["version"] != active[ref["id"]]["version"])
               or (ref["version"] == "orders" and ref["id"] != reply["context"].get("order_id"))
               for ref in reply["citations"]):
            errors.append("引用不适用")
        if errors:
            failures.append({"id": case["id"], "checks": errors,
                             "query": case["messages"][-1]["content"], "received": reply["text"]})
        actions[reply["mode"]["generator"]] += 1
        viable = {
            source_key(document) for document in shop.documents
        }
        relevant_sets = [items for items in expected["evidence_sets"] if items and set(items) <= viable]
        retrieved = None
        if expected["action"] == "answer" and relevant_sets:
            query, ids = query_for(shop, case)
            as_of = case.get("context", {}).get("as_of", shop.as_of)
            candidates = shop.candidates(query, as_of, ids)
            retrieved = supported(relevant_sets, {source_key(source) for source in candidates[:5]})
        measured.append({"id": case["id"], "passed": not errors, "complete_at_5": retrieved})
    count = len(measured)
    if not count:
        raise ValueError("No cases to evaluate")
    retrieved = [row["complete_at_5"] for row in measured if row["complete_at_5"] is not None]
    passed = count - len(failures)
    return {
        "label": label, "created_at": datetime.now(timezone.utc).isoformat(), "cases": count,
        "passed": passed, "mode": mode, "data_sha256": hashlib.sha256(Path(cases).read_bytes()).hexdigest(),
        "facts_sha256": hashlib.sha256(Path(facts_path).read_bytes()).hexdigest(),
        "metrics": {"用例通过率": f"{passed}/{count}",
                    "必要证据齐全 @5（可检索子集）": f"{sum(retrieved)}/{len(retrieved)}",
                    "引擎响应 P95": f"{sorted(latencies)[math.ceil(count * .95) - 1]:.1f} ms"},
        "router_requests": dict(actions), "failures": failures, "per_case": measured,
    }


def write_report(path, report):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scratch.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=ROOT / "data" / "gold.jsonl", type=Path)
    parser.add_argument("--facts", default=ROOT / "data" / "facts.json", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--label", default="本地工作台独立金标")
    parser.add_argument("--base-reranker")
    parser.add_argument("--reranker")
    parser.add_argument("--embedding")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--hardware", default="local")
    parser.add_argument("--llm-url")
    args = parser.parse_args()
    dense = LocalScores(args.embedding, args.device, embedding=True) if args.embedding else None
    router = LocalRouter(args.llm_url, "Qwen/Qwen3.8-27B") if args.llm_url else None
    rerank = LocalScores(args.reranker, args.device) if args.reranker else None
    mode = {"ranker_model": str(args.reranker or "BM25"), "dense": str(args.embedding or "off"),
            "router": "vLLM" if router else "rules", "hardware": args.hardware, "scorer_device": args.device}
    report = evaluate(Shop(args.facts, rerank, dense, router), args.cases, args.label, mode, args.facts)
    if args.base_reranker:
        del rerank
        if args.device == "cuda":
            import torch
            torch.cuda.empty_cache()
        base = LocalScores(args.base_reranker, args.device)
        baseline = evaluate(Shop(args.facts, base, dense, router), args.cases,
                            args.label + " / 原始重排", dict(mode, ranker_model=str(args.base_reranker)), args.facts)
        for field in ("passed", "complete_at_5"):
            pairs = [(first[field], last[field]) for first, last in zip(baseline["per_case"], report["per_case"])
                     if first[field] is not None and last[field] is not None]
            report["metrics"][f"{field} 由错转对 / 由对转错"] = (
                f"{sum(not first and last for first, last in pairs)} / {sum(first and not last for first, last in pairs)}"
            )
        write_report(args.output.with_name(args.output.stem + "-base.json"), baseline)
    write_report(args.output, report)
    print(f'{report["passed"]}/{report["cases"]} | {args.output}')


if __name__ == "__main__":
    main()
