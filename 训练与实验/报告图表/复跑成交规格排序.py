"""CPU ranking replay for the two frozen retail purchased-product panels."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
from 复跑新增商品问答 import PANEL, PANEL_SHA256, import_from, load_cases, wording, questioned

PROTOCOL_SHA256 = "55c2b22ab1265849e2b16634ae9b56854006e78a928b5382b4556e1989d47cf4"


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def prepare(rank, replay, generalization, fs, purchased):
    products, prior = generalization.load_cases()
    _, additional = load_cases(replay, generalization, [])
    prior_rank = replay.read(HERE / "同题排序结果.json")
    seen = {wording(question) for question in questioned(prior_rank)}
    rows, excluded = [], {}
    for case in prior + additional:
        key = case["id"]
        item = products[case["line"]]
        field = case["field"]
        normalized = wording(case["question"])
        if case["group"] != "paraphrase" or field not in item["fields"] or not case["need"]:
            excluded[key] = "no published target field"
            continue
        if normalized in seen:
            excluded[key] = "duplicate normalized question"
            continue
        seen.add(normalized)
        fields = sorted(item["fields"])
        roles = {name: purchased.role_definition(name, item["fields"][name], item["name"],
                                                  fs.ROLES, item["category"]) for name in fields}
        question = case["question"].strip(" 。?？!！")
        question = purchased.DISMISSED_CONTEXT.sub("", question).strip() or question
        query, texts = fs.model_inputs(fields, item["edition"] or item["name"], question, roles=roles)
        rows.append(dict(id=key, sku=case["line"], product=item["name"], edition=item["edition"],
                         source_url=item["source_url"], question=case["question"], gold=field,
                         cited_value=item["fields"][field], query=query,
                         candidates=dict(zip(fields, texts, strict=True))))
    return dict(
        protocol="Rank every published field on the bought SKU, without rule-based scope filters, "
        "null candidate, value text, answer rules, or threshold. Use production query/role rendering. "
        "Include all evidenced paraphrase labels from both panels after NFKC/casefold/punctuation deduplication. "
        "Break score ties by field name. Independent of Figure 6 synthetic SKU panel, uses previously "
        "published answer-evaluation questions, without a prospective holdout claim.",
        ranker_settings=dict(bm25=dict(k1=1.2, b=0.75, tokens="Han characters and lowercase alphanumeric runs"),
                             bge_small=dict(pooling="normalized CLS cosine", max_length=512),
                             cross_encoders=dict(max_length=256, truncation="longest_first", padding_multiple=8)),
        inputs={"generalization.tsv": generalization.PANEL_SHA256, PANEL.name: PANEL_SHA256,
                "figure6_question_candidate_labels": digest(prior_rank["rows"] and [
                    [row["id"], row["query"], row["gold"], row["candidates"]] for row in prior_rank["rows"]])},
        excluded=excluded, rows=rows)


def score(rows, rank, fs, threads):
    import torch
    import torch.nn.functional as nnf
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    small = rank.APP / "models/bge-small-zh-dialogue"
    if fs.digest(small / "model.safetensors") != rank.SMALL_SHA:
        raise RuntimeError("Unexpected BGE-small checkpoint")
    tokenizer = AutoTokenizer.from_pretrained(small, local_files_only=True)
    encoder = AutoModel.from_pretrained(small, local_files_only=True, use_safetensors=True).eval()
    texts = sorted({text for row in rows for text in [row["query"], *row["candidates"].values()]})
    vectors = {}
    print("BM25 and BGE-small", flush=True)
    with torch.inference_mode():
        for start in range(0, len(texts), 16):
            batch = texts[start:start + 16]
            tokens = tokenizer(batch, padding=True, truncation=True, max_length=512, return_tensors="pt")
            embeddings = nnf.normalize(encoder(**tokens).last_hidden_state[:, 0], dim=1)
            vectors.update(zip(batch, embeddings, strict=True))
    for row in rows:
        query, candidates = row["query"], row["candidates"]
        row["scores"] = dict(bm25=dict(zip(candidates, rank.bm25_scores(query, list(candidates.values())), strict=True)),
                             bge_small={key: float(vectors[query] @ vectors[text]) for key, text in candidates.items()})
    del encoder, vectors

    base = rank.APP / "models/bge-reranker-v2-m3"
    pins = fs.verify_base(base)
    adapter = rank.APP / "work/v169-targeted-panel/selected.pt"
    receipt = json.loads((rank.PANEL / "result.json").read_bytes())
    adapter_sha = fs.digest(adapter)
    if adapter_sha != receipt["arms"][receipt["selected_weight"]]:
        raise RuntimeError("Unexpected released LoRA checkpoint")
    from transformers import AutoModelForSequenceClassification

    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    for arm in ("frozen_reranker", "released"):
        print(arm, flush=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            base, local_files_only=True, num_labels=1, use_safetensors=True, trust_remote_code=False)
        if arm == "released":
            model = fs.attach_adapter(model, pins, adapter)
        model.cpu().eval()
        with torch.inference_mode():
            for row in rows:
                candidates = row["candidates"]
                tokens = tokenizer([row["query"]] * len(candidates), list(candidates.values()), padding=True,
                                   max_length=256, pad_to_multiple_of=8, truncation="longest_first",
                                   return_tensors="pt")
                values = model(**tokens).logits.float().flatten().tolist()
                row["scores"][arm] = dict(zip(candidates, values, strict=True))
        del model
    return dict(bge_small={p.name: fs.digest(p) for p in sorted(small.iterdir()) if p.is_file()},
                frozen_reranker=pins, released_adapter=adapter_sha)


def summarize(rows, rank):
    for row in rows:
        if not all(math.isfinite(value) for scores in row["scores"].values() for value in scores.values()):
            raise ValueError(f"Non-finite score: {row['id']}")
        row["orders"] = {key: rank.candidate_order(scores) for key, scores in row["scores"].items()}
        row["ranks"] = {key: order.index(row["gold"]) + 1 for key, order in row["orders"].items()}
    counts = {}
    for arm in rows[0]["ranks"]:
        ranks = [row["ranks"][arm] for row in rows]
        counts[arm] = dict(n=len(ranks), top1=ranks.count(1), top2=sum(r <= 2 for r in ranks),
                           mrr=sum(1 / r for r in ranks) / len(ranks), ranks=dict(sorted(Counter(ranks).items())))
    transition = Counter(
        "better" if row["ranks"]["released"] < row["ranks"]["frozen_reranker"]
        else "worse" if row["ranks"]["released"] > row["ranks"]["frozen_reranker"] else "equal"
        for row in rows)
    return dict(arms=counts, released_vs_frozen=dict(transition))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--output", type=Path, default=HERE / "成交规格排序补测.json")
    parser.add_argument("--protocol-only", action="store_true")
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
                      TOKENIZERS_PARALLELISM="false")
    rank = import_from(HERE / "独立排序对照.py")
    replay = import_from(HERE / "复跑成交问答.py")
    sys.path[:0] = [str(rank.APP / "work" / directory) for directory in
                    ("v169-recovery", "v169-model", "v169-runtime", "v168-runtime", "v167-runtime")]
    import field_suggestions as fs
    import purchased_answers as purchased
    generalization = import_from(replay.CHECKS / "purchased-model-generalization.py")
    data = prepare(rank, replay, generalization, fs, purchased)
    protocol = digest(data)
    print(f"{len(data['rows'])} questions; {sum(len(row['candidates']) for row in data['rows'])} pairs; "
          f"{len(data['excluded'])} exclusions; protocol {protocol}", flush=True)
    if protocol != PROTOCOL_SHA256:
        raise RuntimeError("Frozen panel or ranking protocol differs")
    if args.protocol_only:
        return
    rows = data["rows"]
    checkpoints = score(rows, rank, fs, args.threads)
    result = dict(**data, protocol_sha256=protocol, checkpoints_sha256=checkpoints,
                  runtime=dict(device="cpu", threads=args.threads,
                               versions={name: version(name) for name in ("torch", "transformers", "peft")}),
                  summary=summarize(rows, rank))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(result["summary"], flush=True)


if __name__ == "__main__":
    main()
