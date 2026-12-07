"""Add BM25 and frozen BGE-small to the two existing CPU reranker panels."""
import argparse
from collections import Counter
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "优势与未见排序补测.json"
SOURCE_SHA256 = "8aaa6f5bd7c083ca346fa36e56cb5b0d9c4c2562820c856cf630fe115aa40454"
ARMS = ("bm25", "bge_small", "frozen_reranker", "released")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "优势与未见四路排序补测.json")
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
                      TOKENIZERS_PARALLELISM="false")
    if digest(SOURCE) != SOURCE_SHA256:
        raise ValueError("Frozen paired CPU input does not match")
    data = json.loads(SOURCE.read_bytes())
    spec = spec_from_file_location("previous_rank", HERE / "独立排序对照.py")
    rank = module_from_spec(spec)
    spec.loader.exec_module(rank)
    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    model_dir = rank.APP / "models/bge-small-zh-dialogue"
    model_pins = {p.name: digest(p) for p in sorted(model_dir.iterdir()) if p.is_file()}
    if model_pins["model.safetensors"] != rank.SMALL_SHA:
        raise ValueError("Unexpected frozen dual encoder")
    rows = [row for panel in data["panels"].values() for row in panel["rows"]]
    if len(rows) != 46:
        raise ValueError("Unexpected number of comparable rows")
    texts = sorted({text for row in rows for text in [row["query"], *row["candidates"].values()]})
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)
    encoder = AutoModel.from_pretrained(model_dir, local_files_only=True, use_safetensors=True,
                                        trust_remote_code=False).eval()
    embeddings = {}
    with torch.inference_mode():
        for start in range(0, len(texts), 16):
            batch = texts[start:start + 16]
            inputs = tokenizer(batch, padding=True, truncation=True, max_length=512, return_tensors="pt")
            cls = torch.nn.functional.normalize(encoder(**inputs).last_hidden_state[:, 0], dim=1)
            embeddings.update(zip(batch, cls, strict=True))

    for row in rows:
        query, candidates = row["query"], row["candidates"]
        new_scores = dict(
            bm25=dict(zip(candidates, rank.bm25_scores(query, list(candidates.values())), strict=True)),
            bge_small={field: float(embeddings[query] @ embeddings[text]) for field, text in candidates.items()})
        for arm in ARMS:
            scores = new_scores[arm] if arm in new_scores else row["scores"][arm]
            if list(scores) != list(candidates) or not all(map(math.isfinite, scores.values())):
                raise ValueError(f"Unexpected scores or candidate order: {row['id']}/{arm}")
            order = rank.candidate_order(scores)
            target_rank = order.index(row["gold"]) + 1
            if arm in new_scores:
                row["scores"][arm], row["orders"][arm], row["ranks"][arm] = scores, order, target_rank
            elif row["orders"][arm] != order or row["ranks"][arm] != target_rank:
                raise ValueError(f"Frozen paired ranks changed: {row['id']}/{arm}")
        for key in ("scores", "orders", "ranks"):
            row[key] = {arm: row[key][arm] for arm in ARMS}

    for name, panel in data["panels"].items():
        summary = panel["summary"]
        stats = {}
        for arm in ARMS:
            ranks = [row["ranks"][arm] for row in panel["rows"]]
            stats[arm] = dict(n=len(ranks), top1=ranks.count(1), top2=sum(r <= 2 for r in ranks),
                              mrr=sum(1 / r for r in ranks) / len(ranks), ranks=dict(sorted(Counter(ranks).items())))
        summary["arms"] = stats
        print(name, {arm: results["top1"] for arm, results in stats.items()}, flush=True)
    data.update(
        baseline_replay=dict(device="cpu", threads=args.threads, source=SOURCE.name, source_sha256=SOURCE_SHA256,
                             bge_small_sha256=model_pins, bge_small_rules="normalized CLS cosine; max_length=512",
                             bm25_rules="Han-character and alphanumeric-run tokenization; k1=1.2; b=0.75; "
                             "document frequencies within each query's three fixed candidates",
                             candidate_count=sum(len(row["candidates"]) for row in rows),
                             distinct_encoded_texts=len(texts)))
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
