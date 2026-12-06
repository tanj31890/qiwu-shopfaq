"""Build supervised groups from actual snapshot-filtered retrieval candidates."""

import argparse
import hashlib
import json
from pathlib import Path

from engine import Shop
from evaluate import query_for, records, source_key, supported
from models import LocalScores


def mine(shop, cases, target):
    groups = []
    for case in records(cases):
        expected = case["expected"]
        if expected["action"] != "answer" or not expected["evidence_sets"]:
            continue
        positive_keys = {key for group in expected["evidence_sets"] for key in group}
        query, product_ids = query_for(shop, case)
        as_of = case.get("context", {}).get("as_of", shop.as_of)
        candidates = shop.candidates(query, as_of, product_ids, limit=16, use_reranker=False)
        if not supported(expected["evidence_sets"], {source_key(row) for row in candidates}):
            continue
        positives = [row for row in candidates if source_key(row) in positive_keys]
        if not positives:
            continue
        topics = {row["topic"] for row in positives}
        negative = []
        for row in candidates:
            if source_key(row) in positive_keys:
                continue
            if row["topic"] in topics and row["topic"] != "catalog":
                continue
            if row["topic"] == "catalog" and row["id"] in product_ids:
                continue
            negative.append(row)
            if len(negative) == 3:
                break
        if len(negative) >= 3:
            groups.append({"id": case["id"], "query": query,
                           "positive": [row["search"] for row in positives],
                           "negative": [row["search"] for row in negative],
                           "positive_ids": [source_key(row) for row in positives],
                           "negative_ids": [source_key(row) for row in negative]})
    if not groups:
        raise ValueError("No supervised groups with three eligible negatives")
    output = "\n".join(json.dumps(group, ensure_ascii=False) for group in groups) + "\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(output.encode())
    temporary.replace(target)
    print(f'{len(groups)} groups | {hashlib.sha256(target.read_bytes()).hexdigest()} | {target}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--embedding")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    dense = LocalScores(args.embedding, args.device, embedding=True) if args.embedding else None
    mine(Shop(dense=dense), args.cases, args.output)


if __name__ == "__main__":
    main()
